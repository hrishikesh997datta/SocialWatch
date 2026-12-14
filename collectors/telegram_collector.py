
"""
SocialWatch - Telegram Collector

Features:
- Multiple public Telegram channels
- Multiple keyword searches
- Multiple regex pattern searches
- OR-based keyword / regex matching
- Date-range filtering
- Paginated collection
- Per-channel collection statistics
- SQLite-compatible standard output

Media files are detected but not downloaded.
"""

import os
import asyncio
import re

from datetime import datetime, timezone, timedelta
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import Channel

from collectors.source_selection import SourceSelectionEngine

from collectors.base_collector import (
    BaseCollector,
    CollectionRequest,
    CollectionResult,
    CollectedPost,
)


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SESSION_PATH = BASE_DIR / "telegram_session"

DEFAULT_BATCH_SIZE = 100
DEFAULT_MAX_MESSAGES = 1000


class TelegramCollector(BaseCollector):

    def __init__(
        self,
        batch_size=DEFAULT_BATCH_SIZE,
        max_messages=DEFAULT_MAX_MESSAGES
    ):
        super().__init__("telegram")

        api_id = os.getenv("TELEGRAM_API_ID")
        api_hash = os.getenv("TELEGRAM_API_HASH")

        if not api_id or not api_hash:
            raise RuntimeError(
                "Telegram API credentials are missing from .env"
            )

        try:
            self.api_id = int(api_id)
        except ValueError:
            raise RuntimeError(
                "TELEGRAM_API_ID must be numeric."
            )

        if not isinstance(batch_size, int) or not 1 <= batch_size <= 100:
            raise ValueError(
                "Batch size must be between 1 and 100."
            )

        if (
            not isinstance(max_messages, int)
            or not 1 <= max_messages <= 1000
        ):
            raise ValueError(
                "Maximum messages must be between 1 and 1000."
            )

        self.batch_size = batch_size
        self.max_messages = max_messages
        self.api_hash = api_hash

        self.client = TelegramClient(
            str(SESSION_PATH),
            self.api_id,
            self.api_hash
        )

    @staticmethod
    def normalize_channel_input(channel):
        """Accept username or public Telegram link."""

        channel = channel.strip().rstrip("/")

        for prefix in (
            "https://t.me/",
            "http://t.me/",
            "https://telegram.me/",
            "http://telegram.me/",
        ):
            if channel.startswith(prefix):
                channel = channel[len(prefix):]
                break

        if channel.startswith("@"):
            channel = channel[1:]

        return channel

    @staticmethod
    def build_message_url(entity, message):
        """Build a public Telegram message URL."""

        username = getattr(entity, "username", None)

        if username:
            return f"https://t.me/{username}/{message.id}"

        return None

    @staticmethod
    def detect_media_type(message):
        """Identify media type without downloading the file."""

        if not message.media:
            return None

        if getattr(message, "photo", None):
            return "image"

        document = getattr(message, "document", None)

        if document:
            mime_type = getattr(document, "mime_type", "") or ""

            if mime_type.startswith("video/"):
                return "video"

            if mime_type.startswith("image/"):
                return "image"

            return "document"

        return "other"

    @staticmethod
    def match_keywords(text, keywords):
        """
        Return keywords found as complete terms or phrases.

        Short terms such as 'EE' will not match inside unrelated
        words such as 'career' or 'between'. Multiword phrases
        allow one or more whitespace characters between words.
        """
        if not text or not keywords:
            return []

        matched = []

        for keyword in keywords:
            keyword = keyword.strip()

            if not keyword:
                continue

            escaped_keyword = re.escape(keyword)
            escaped_keyword = escaped_keyword.replace(r"\ ", r"\s+")

            pattern = re.compile(
                rf"(?<!\w){escaped_keyword}(?!\w)",
                re.IGNORECASE | re.UNICODE
            )

            if pattern.search(text):
                matched.append(keyword)

        return matched

    @staticmethod
    def match_regex(text, compiled_patterns):
        """Return regex patterns that match the message."""

        matches = []

        for pattern_text, compiled_pattern in compiled_patterns:

            if compiled_pattern.search(text or ""):
                matches.append(pattern_text)

        return matches

    async def collect_async(
        self,
        request: CollectionRequest,
        channels: list[str] | None = None
    ) -> CollectionResult:

        self.validate_request(request)

        result = CollectionResult(
            platform="telegram",
            status="running"
        )

        # Use the shared source-selection engine.
        source_engine = SourceSelectionEngine()

        if request.collection_mode == "discovery":
            selection = source_engine.select(request)

            result.status = "failed"
            result.errors.extend(selection.errors)
            result.update_counts()
            return result

        if request.sources:
            selection = source_engine.select(request)

            if selection.status != "completed":
                result.status = "failed"
                result.errors.extend(selection.errors)
                result.update_counts()
                return result

            selected_channels = [
                source.source_id for source in selection.sources
            ]

        elif channels:
            # Backward compatibility for older callers that still pass
            # channels separately instead of using request.sources.
            selected_channels = [
                source_engine.normalize_source(
                    "telegram", channel
                ).source_id
                for channel in channels
                if isinstance(channel, str) and channel.strip()
            ]

        else:
            result.status = "failed"
            result.errors.append(
                "No targeted sources were provided. "
                "Add public Telegram channels to request.sources."
            )
            result.update_counts()
            return result

        if not selected_channels:
            result.status = "failed"
            result.errors.append(
                "At least one valid public Telegram channel is required."
            )
            result.update_counts()
            return result

        if not request.keywords and not request.regex_patterns:
            result.status = "failed"
            result.errors.append(
                "At least one keyword or regex pattern is required."
            )
            result.update_counts()
            return result

        # Remove duplicate channels while preserving input order.
        channels = list(dict.fromkeys(
            self.normalize_channel_input(channel)
            for channel in selected_channels
            if isinstance(channel, str) and channel.strip()
        ))

        if not channels:
            result.status = "failed"
            result.errors.append(
                "No valid channel inputs were provided."
            )
            result.update_counts()
            return result


        # Compile regex patterns once before connecting to Telegram.
        compiled_patterns = []

        for pattern in request.regex_patterns:
            compiled_patterns.append(
                (pattern, re.compile(pattern, re.IGNORECASE))
            )

        start = datetime.strptime(
            request.start_date, "%Y-%m-%d"
        ).replace(tzinfo=timezone.utc)

        end = datetime.strptime(
            request.end_date, "%Y-%m-%d"
        ).replace(
            hour=23,
            minute=59,
            second=59,
            microsecond=999999,
            tzinfo=timezone.utc
        )

        stop_collection = False

        try:
            await self.client.start()

            for channel in channels:

                channel_stats = {
                    "scanned": 0,
                    "matched": 0,
                    "keyword_matches": 0,
                    "regex_matches": 0,
                    "both_matches": 0,
                    "errors": []
                }

                result.channel_stats[channel] = channel_stats

                try:
                    entity = await self.client.get_entity(channel)

                    if not isinstance(entity, Channel):
                        error_message = (
                            "Entity is not a Telegram channel. Skipping."
                        )
                        channel_stats["errors"].append(error_message)
                        result.errors.append(
                            f"{channel}: {error_message}"
                        )
                        continue

                    scanned_count = 0
                    matched_count = 0
                    batch_number = 0
                    offset_id = 0
                    reached_start_date = False

                    print(f"\nStarting collection: {channel}")

                    while scanned_count < self.max_messages:

                        remaining = (
                            self.max_messages - scanned_count
                        )

                        current_batch_size = min(
                            self.batch_size,
                            remaining
                        )

                        messages = []

                        async for message in self.client.iter_messages(
                            entity,
                            limit=current_batch_size,
                            offset_id=offset_id,
                            offset_date=(
                                end + timedelta(seconds=1)
                                if offset_id == 0 else None
                            )
                        ):
                            messages.append(message)

                        if not messages:
                            print("No more accessible messages.")
                            break

                        batch_number += 1
                        batch_scanned = 0

                        for message in messages:

                            if not message.date:
                                continue

                            published_at = message.date.astimezone(
                                timezone.utc
                            )

                            if published_at > end:
                                continue

                            if published_at < start:
                                reached_start_date = True
                                break

                            scanned_count += 1
                            batch_scanned += 1

                            message_text = message.message or ""

                            if not message_text.strip():
                                continue

                            # Evaluate both search methods.
                            keyword_matches = self.match_keywords(
                                message_text,
                                request.keywords
                            )

                            regex_matches = self.match_regex(
                                message_text,
                                compiled_patterns
                            )

                            # OR logic:
                            # Collect if keyword OR regex matches.
                            if not keyword_matches and not regex_matches:
                                continue

                            username = (
                                getattr(entity, "username", None)
                                or str(entity.id)
                            )

                            media_type = self.detect_media_type(message)

                            post = CollectedPost(
                                platform="telegram",
                                # Telegram message IDs are unique only within a channel.
                                # Include the channel ID to prevent cross-channel DB collisions.
                                external_post_id=f"TG-{entity.id}-{message.id}",
                                external_account_id=str(entity.id),
                                username=username,
                                display_name=getattr(
                                    entity, "title", None
                                ),
                                text=message_text,
                                published_at=published_at.isoformat(),
                                post_url=self.build_message_url(
                                    entity, message
                                ),
                                views=getattr(message, "views", 0) or 0,
                                media_type=media_type,
                                media_urls=[],
                                source_type="live",
                                raw_metadata={
                                    "channel_username": username,
                                    "message_id": message.id,
                                    "contains_media": bool(message.media),
                                    "media_downloaded": False,
                                    "batch_number": batch_number,
                                    "text_or_caption": True,
                                    "keyword_matches": keyword_matches,
                                    "regex_matches": regex_matches,
                                    "match_type": (
                                        "both"
                                        if keyword_matches and regex_matches
                                        else "keyword"
                                        if keyword_matches
                                        else "regex"
                                    )
                                }
                            )

                            result.posts.append(post)
                            matched_count += 1

                            if keyword_matches and regex_matches:
                                channel_stats["both_matches"] += 1
                            elif keyword_matches:
                                channel_stats["keyword_matches"] += 1
                            elif regex_matches:
                                channel_stats["regex_matches"] += 1

                        print(
                            f"Batch {batch_number}: "
                            f"examined {batch_scanned}; "
                            f"total examined {scanned_count}; "
                            f"matched {matched_count}."
                        )

                        # Continue from the oldest message in this batch.
                        offset_id = messages[-1].id

                        if reached_start_date:
                            print("Reached requested start date.")
                            break

                        if len(messages) < current_batch_size:
                            print("Reached available channel history.")
                            break

                    channel_stats["scanned"] = scanned_count
                    channel_stats["matched"] = matched_count

                    print(
                        f"\n{channel}: collection finished. "
                        f"Examined {scanned_count}; "
                        f"matched {matched_count}."
                    )

                    if scanned_count >= self.max_messages:
                        print("Maximum message limit reached.")

                except FloodWaitError as error:
                    error_message = (
                        f"Telegram requested a wait of "
                        f"{error.seconds} seconds. "
                        "Collection stopped to respect rate limits."
                    )

                    channel_stats["errors"].append(error_message)
                    result.errors.append(
                        f"{channel}: {error_message}"
                    )

                    stop_collection = True
                    break

                except Exception as error:
                    error_message = (
                        f"{type(error).__name__}: {error}"
                    )

                    channel_stats["errors"].append(error_message)
                    result.errors.append(
                        f"{channel}: {error_message}"
                    )

                    # Continue with the next channel.
                    continue

                if stop_collection:
                    break

        except Exception as error:
            result.errors.append(
                f"Telegram connection error: "
                f"{type(error).__name__}: {error}"
            )

        finally:
            if self.client.is_connected():
                await self.client.disconnect()

        result.status = (
            "completed_with_errors"
            if result.errors
            else "completed"
        )

        result.update_counts()

        return result

    def collect(
        self,
        request: CollectionRequest,
        channels: list[str] | None = None
    ) -> CollectionResult:
        """Run collection using request.sources or legacy channels."""

        return asyncio.run(
            self.collect_async(request, channels)
        )
