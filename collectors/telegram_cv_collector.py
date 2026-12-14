"""
SocialWatch - Telegram Computer Vision Image Collector

Collects image media from selected public Telegram channels without
changing the existing Telegram text collector or CV similarity engine.

Outputs:
- sample_data/telegram_cv/images/<channel>/<channel>_<message_id>.<ext>
- sample_data/telegram_cv/image_manifest.csv
- sample_data/telegram_cv/collection_log.json

Credentials are read from the project's .env:
    TELEGRAM_API_ID
    TELEGRAM_API_HASH

Uses a dedicated Telethon session:
    socialwatch_cv_session
"""

import argparse
import asyncio
import csv
import json
import mimetypes
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import Channel


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_CHANNELS = [
    "IntCyberDigest",
    "visual_hedonist",
    "techcrunchcom",
    "ieofficial",
    "SamMobileNews",
]
DEFAULT_MESSAGE_LIMIT = 200
SESSION_PATH = BASE_DIR / "socialwatch_cv_session"
OUTPUT_DIR = BASE_DIR / "sample_data" / "telegram_cv"
IMAGE_DIR = OUTPUT_DIR / "images"
MANIFEST_PATH = OUTPUT_DIR / "image_manifest.csv"
LOG_PATH = OUTPUT_DIR / "collection_log.json"

MANIFEST_FIELDS = [
    "account_id",
    "image_path",
    "platform",
    "username",
    "image_type",
    "channel_title",
    "channel_id",
    "message_id",
    "published_at",
    "caption",
    "post_url",
    "mime_type",
    "file_size_bytes",
    "collected_at",
]


def safe_name(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip())
    return value.strip("_") or "telegram_channel"


def normalize_channel(value: str) -> str:
    value = value.strip().rstrip("/")
    for prefix in ("https://t.me/", "http://t.me/",
                   "https://telegram.me/", "http://telegram.me/"):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    if value.startswith("@"):
        value = value[1:]
    return value


def public_post_url(username, message_id):
    if not username:
        return ""
    return f"https://t.me/{username}/{message_id}"


def get_image_mime(message):
    """Return an image MIME type, or None when the message isn't an image."""
    if getattr(message, "photo", None):
        return "image/jpeg"

    document = getattr(message, "document", None)
    if document:
        mime_type = getattr(document, "mime_type", None) or ""
        if mime_type.lower().startswith("image/"):
            return mime_type.lower()

    return None


def extension_for_mime(mime_type):
    extension = mimetypes.guess_extension(mime_type or "") or ".img"
    # Keep common Telegram image formats conventional.
    if extension == ".jpe":
        extension = ".jpg"
    return extension


async def collect(args):
    api_id_raw = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")

    if not api_id_raw or not api_hash:
        raise RuntimeError(
            "Telegram API credentials are missing. Add TELEGRAM_API_ID "
            "and TELEGRAM_API_HASH to the project .env file."
        )

    try:
        api_id = int(api_id_raw)
    except ValueError as exc:
        raise RuntimeError("TELEGRAM_API_ID must be numeric.") from exc

    channels = list(dict.fromkeys(
        normalize_channel(channel) for channel in args.channels
        if channel and channel.strip()
    ))
    if not channels:
        raise RuntimeError("Provide at least one public Telegram channel.")

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    client = TelegramClient(str(SESSION_PATH), api_id, api_hash)

    rows = []
    channel_summaries = []
    run_started = datetime.now(timezone.utc).isoformat()

    try:
        await client.start()
        print("Telegram connection established.")
        print(f"Dedicated session: {SESSION_PATH}")
        print(f"Channels: {len(channels)} | Message limit/channel: {args.limit}")

        for channel_input in channels:
            summary = {
                "channel_input": channel_input,
                "channel_id": None,
                "channel_title": None,
                "username": None,
                "messages_examined": 0,
                "image_messages_found": 0,
                "images_downloaded": 0,
                "download_errors": 0,
                "status": "running",
                "errors": [],
            }
            channel_summaries.append(summary)

            try:
                entity = await client.get_entity(channel_input)
                if not isinstance(entity, Channel):
                    raise ValueError("Resolved Telegram entity is not a channel.")

                username = getattr(entity, "username", None) or ""
                title = getattr(entity, "title", None) or channel_input
                channel_id = str(entity.id)
                channel_slug = safe_name(username or title)

                summary.update({
                    "channel_id": channel_id,
                    "channel_title": title,
                    "username": username,
                })

                channel_dir = IMAGE_DIR / channel_slug
                channel_dir.mkdir(parents=True, exist_ok=True)

                print(f"\nCollecting: {title} (@{username or 'no-public-username'})")

                async for message in client.iter_messages(
                    entity,
                    limit=args.limit
                ):
                    summary["messages_examined"] += 1

                    mime_type = get_image_mime(message)
                    if not mime_type:
                        continue

                    summary["image_messages_found"] += 1
                    extension = extension_for_mime(mime_type)
                    filename = f"{channel_slug}_{message.id}{extension}"
                    destination = channel_dir / filename

                    try:
                        if not destination.exists():
                            downloaded = await client.download_media(
                                message,
                                file=str(destination)
                            )
                            if not downloaded:
                                raise IOError("Telegram returned no downloaded file path.")
                            actual_path = Path(downloaded)
                        else:
                            actual_path = destination

                        if not actual_path.exists() or actual_path.stat().st_size == 0:
                            raise IOError("Downloaded image is missing or empty.")

                        actual_path = actual_path.resolve()
                        published_at = (
                            message.date.astimezone(timezone.utc).isoformat()
                            if message.date else ""
                        )
                        rows.append({
                            "account_id": channel_id,
                            "image_path": str(actual_path),
                            "platform": "telegram",
                            "username": username,
                            "image_type": "image",
                            "channel_title": title,
                            "channel_id": channel_id,
                            "message_id": str(message.id),
                            "published_at": published_at,
                            "caption": (message.message or "").replace("\r", " ").replace("\n", " "),
                            "post_url": public_post_url(username, message.id),
                            "mime_type": mime_type,
                            "file_size_bytes": actual_path.stat().st_size,
                            "collected_at": datetime.now(timezone.utc).isoformat(),
                        })
                        summary["images_downloaded"] += 1
                        print(
                            f"  Downloaded image {summary['images_downloaded']}: "
                            f"message {message.id}"
                        )

                    except FloodWaitError as error:
                        wait_seconds = int(error.seconds)
                        summary["errors"].append(
                            f"FloodWait: Telegram requested {wait_seconds}s wait."
                        )
                        print(
                            f"Telegram rate limit reached. Waiting {wait_seconds}s "
                            "before continuing."
                        )
                        await asyncio.sleep(wait_seconds)
                        # Retry this message once after the server-requested wait.
                        try:
                            downloaded = await client.download_media(
                                message,
                                file=str(destination)
                            )
                            if not downloaded:
                                raise IOError("Telegram returned no downloaded file path.")
                            actual_path = Path(downloaded).resolve()
                            if not actual_path.exists() or actual_path.stat().st_size == 0:
                                raise IOError("Downloaded image is missing or empty.")

                            published_at = (
                                message.date.astimezone(timezone.utc).isoformat()
                                if message.date else ""
                            )
                            rows.append({
                                "account_id": channel_id,
                                "image_path": str(actual_path),
                                "platform": "telegram",
                                "username": username,
                                "image_type": "image",
                                "channel_title": title,
                                "channel_id": channel_id,
                                "message_id": str(message.id),
                                "published_at": published_at,
                                "caption": (message.message or "").replace("\r", " ").replace("\n", " "),
                                "post_url": public_post_url(username, message.id),
                                "mime_type": mime_type,
                                "file_size_bytes": actual_path.stat().st_size,
                                "collected_at": datetime.now(timezone.utc).isoformat(),
                            })
                            summary["images_downloaded"] += 1
                        except Exception as retry_error:
                            summary["download_errors"] += 1
                            summary["errors"].append(
                                f"Message {message.id} retry failed: "
                                f"{type(retry_error).__name__}: {retry_error}"
                            )
                    except Exception as error:
                        summary["download_errors"] += 1
                        summary["errors"].append(
                            f"Message {message.id}: "
                            f"{type(error).__name__}: {error}"
                        )

                summary["status"] = (
                    "completed_with_errors"
                    if summary["errors"] or summary["download_errors"]
                    else "completed"
                )
                print(
                    f"Finished {channel_input}: examined "
                    f"{summary['messages_examined']}, image posts "
                    f"{summary['image_messages_found']}, downloaded "
                    f"{summary['images_downloaded']}."
                )

            except Exception as error:
                summary["status"] = "failed"
                summary["errors"].append(
                    f"{type(error).__name__}: {error}"
                )
                print(f"Channel failed: {channel_input}: {error}")

        # Rewrite the manifest once, after all channels have been processed.
        with MANIFEST_PATH.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
            writer.writeheader()
            writer.writerows(rows)

        log = {
            "project": "SocialWatch",
            "module": "Telegram CV Image Collection",
            "started_at": run_started,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "session_name": SESSION_PATH.name,
            "message_limit_per_channel": args.limit,
            "channels_requested": channels,
            "total_images_downloaded": len(rows),
            "manifest_path": str(MANIFEST_PATH.resolve()),
            "image_directory": str(IMAGE_DIR.resolve()),
            "channels": channel_summaries,
            "notes": [
                "Images are downloaded without intentional re-encoding.",
                "Channel IDs are used as account_id so the CV engine compares "
                "images across channels and excludes within-channel pairs.",
                "Live Telegram data has no automatic ground truth; manually "
                "label pairs before calculating accuracy metrics.",
                "Respect Telegram rate limits, channel access restrictions, "
                "privacy, and content rights."
            ],
        }
        LOG_PATH.write_text(
            json.dumps(log, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

        print("\n" + "=" * 62)
        print("SOCIALWATCH - TELEGRAM CV IMAGE COLLECTION")
        print("=" * 62)
        print(f"Channels processed: {len(channel_summaries)}")
        print(f"Images downloaded: {len(rows)}")
        print(f"Manifest: {MANIFEST_PATH}")
        print(f"Collection log: {LOG_PATH}")
        print("=" * 62)

    finally:
        if client.is_connected():
            await client.disconnect()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Download image posts from public Telegram channels for SocialWatch CV testing."
    )
    parser.add_argument(
        "--channels",
        nargs="+",
        default=DEFAULT_CHANNELS,
        help="Public Telegram usernames or t.me links."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_MESSAGE_LIMIT,
        help="Maximum recent messages examined per channel (1-1000)."
    )
    args = parser.parse_args()

    if not 1 <= args.limit <= 1000:
        parser.error("--limit must be between 1 and 1000.")

    return args


if __name__ == "__main__":
    try:
        asyncio.run(collect(parse_args()))
    except KeyboardInterrupt:
        print("\nCollection interrupted by user.")
        sys.exit(1)
    except Exception as error:
        print(f"\nCollection failed: {type(error).__name__}: {error}")
        sys.exit(1)
