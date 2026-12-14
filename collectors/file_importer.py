
import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from database import db
from database import repository
from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost,
)


SUPPORTED_PLATFORMS = {"telegram", "x", "youtube"}

ALIASES = {
    "platform": ["platform", "source_platform"],
    "external_post_id": ["external_post_id", "post_id", "id"],
    "username": ["username", "author", "account_username"],
    "text": ["text", "content", "message", "description"],
    "published_at": ["published_at", "timestamp", "date", "created_at"],
    "external_account_id": ["external_account_id", "account_id"],
    "display_name": ["display_name", "author_name"],
    "post_url": ["post_url", "url", "link"],
    "likes": ["likes", "like_count"],
    "shares": ["shares", "share_count", "retweets"],
    "views": ["views", "view_count"],
    "comments": ["comments", "comment_count"],
    "media_type": ["media_type"],
    "media_urls": ["media_urls", "media_url"],
    "language": ["language", "lang"],
}


def first_value(record, aliases):
    for key in aliases:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return value
    return None


def parse_timestamp(value):
    if value is None:
        raise ValueError("Missing published_at/date/timestamp")

    if isinstance(value, (int, float)):
        parsed = datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            parsed_date = date.fromisoformat(text)
            parsed = datetime.combine(
                parsed_date, datetime.min.time(), tzinfo=timezone.utc
            )

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.isoformat()


def parse_integer(value, field_name):
    if value is None or str(value).strip() == "":
        return 0

    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a whole number")

    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{field_name} must be a whole number")

    if not number.is_finite():
        raise ValueError(f"{field_name} must be a finite whole number")

    if number != number.to_integral_value():
        raise ValueError(
            f"{field_name} must be a whole number; "
            "decimal values are not allowed"
        )

    if number < 0:
        raise ValueError(f"{field_name} cannot be negative")

    return int(number)


def parse_media_urls(value):
    if value is None or value == "":
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()

    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except json.JSONDecodeError:
            pass

    return [text]


def load_records(file_path):
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    extension = path.suffix.lower()

    if extension == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    if extension == ".json":
        with path.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)

        if isinstance(data, list):
            return data

        if isinstance(data, dict) and isinstance(data.get("posts"), list):
            return data["posts"]

        raise ValueError(
            "JSON must contain a list of post records or an object "
            "with a 'posts' array."
        )

    raise ValueError("Only .csv and .json files are supported.")


def normalise_record(record, row_number, start_date, end_date):
    if not isinstance(record, dict):
        raise ValueError("Record must be a JSON object or CSV row")

    values = {
        field: first_value(record, aliases)
        for field, aliases in ALIASES.items()
    }

    platform = str(values["platform"] or "").strip().lower()
    if platform not in SUPPORTED_PLATFORMS:
        raise ValueError(f"Unsupported or missing platform: {platform!r}")

    external_post_id = values["external_post_id"]
    if external_post_id is None:
        raise ValueError("Missing post ID")

    username = values["username"]
    if username is None:
        raise ValueError("Missing username/author")

    text = values["text"]
    if text is None or not str(text).strip():
        raise ValueError("Missing or empty post text")

    published_at = parse_timestamp(values["published_at"])
    published_date = datetime.fromisoformat(published_at).date()

    if published_date < start_date or published_date > end_date:
        return None, "outside_date_range"

    media_urls = parse_media_urls(values["media_urls"])

    raw_metadata = {
        "import_source": "file_import",
        "input_row": row_number,
        "original_record": record,
    }

    post = CollectedPost(
        platform=platform,
        external_post_id=str(external_post_id).strip(),
        username=str(username).strip(),
        text=str(text).strip(),
        published_at=published_at,
        external_account_id=(
            str(values["external_account_id"]).strip()
            if values["external_account_id"] is not None
            else None
        ),
        display_name=(
            str(values["display_name"]).strip()
            if values["display_name"] is not None
            else None
        ),
        post_url=(
            str(values["post_url"]).strip()
            if values["post_url"] is not None
            else None
        ),
        likes=parse_integer(values["likes"], "likes"),
        shares=parse_integer(values["shares"], "shares"),
        views=parse_integer(values["views"], "views"),
        comments=parse_integer(values["comments"], "comments"),
        media_type=values["media_type"],
        media_urls=media_urls,
        language=values["language"],
        source_type="imported",
        raw_metadata=raw_metadata,
    )

    post.validate()
    return post, None


def import_file(file_path, topic, start_date_text, end_date_text):
    start_date = date.fromisoformat(start_date_text)
    end_date = date.fromisoformat(end_date_text)

    if end_date < start_date:
        raise ValueError("End date cannot be earlier than start date")

    records = load_records(file_path)

    if not records:
        raise ValueError("Input file contains no records")

    grouped_posts = defaultdict(list)
    rejected_rows = []
    outside_date_range = 0

    for row_number, record in enumerate(records, start=1):
        try:
            post, reason = normalise_record(
                record, row_number, start_date, end_date
            )

            if reason == "outside_date_range":
                outside_date_range += 1
                continue

            grouped_posts[post.platform].append(post)

        except Exception as error:
            rejected_rows.append({
                "row": row_number,
                "error": f"{type(error).__name__}: {error}",
            })

    if not grouped_posts:
        raise ValueError(
            "No valid records remain inside the requested date range. "
            f"Rejected: {len(rejected_rows)}; "
            f"outside date range: {outside_date_range}."
        )

    platforms = sorted(grouped_posts.keys())

    request_by_platform = {}
    result_by_platform = {}

    for platform in platforms:
        request = CollectionRequest(
            topic=topic,
            keywords=[],
            start_date=start_date_text,
            end_date=end_date_text,
            platform=platform,
            regex_patterns=[],
            collection_mode="targeted",
            sources=[],
        )

        posts = grouped_posts[platform]
        result = CollectionResult(
            platform=platform,
            status="completed",
            posts=posts,
        )
        result.update_counts()

        request_by_platform[platform] = request
        result_by_platform[platform] = result

    investigation_id = repository.create_investigation(
        topic=topic,
        start_date=start_date_text,
        end_date=end_date_text,
        platforms=platforms,
    )

    persistence_summaries = {}

    try:
        for platform in platforms:
            summary = repository.add_collection_to_investigation(
                investigation_id,
                request_by_platform[platform],
                result_by_platform[platform],
            )
            persistence_summaries[platform] = summary

            if summary.get("errors"):
                result_by_platform[platform].status = "completed_with_errors"
                result_by_platform[platform].errors.extend(summary["errors"])

        repository.finalize_investigation(
            investigation_id,
            result_by_platform,
        )

    except Exception:
        # Do not report a successful import if finalisation fails.
        raise

    saved = sum(
        item.get("posts_saved", 0)
        for item in persistence_summaries.values()
    )
    reused = sum(
        item.get("posts_reused", 0)
        for item in persistence_summaries.values()
    )
    skipped = sum(
        item.get("posts_skipped", 0)
        for item in persistence_summaries.values()
    )
    persistence_errors = sum(
        len(item.get("errors", []))
        for item in persistence_summaries.values()
    )

    return {
        "investigation_id": investigation_id,
        "topic": topic,
        "date_range": {
            "start": start_date_text,
            "end": end_date_text,
        },
        "platforms": platforms,
        "input_records": len(records),
        "valid_records": sum(len(posts) for posts in grouped_posts.values()),
        "posts_saved": saved,
        "posts_reused": reused,
        "posts_skipped": skipped,
        "outside_date_range": outside_date_range,
        "rejected_records": len(rejected_rows),
        "persistence_errors": persistence_errors,
        "rejected_rows": rejected_rows,
        "persistence_details": persistence_summaries,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Import CSV or JSON social media posts into SocialWatch."
    )
    parser.add_argument("--file", required=True, help="Input CSV or JSON file")
    parser.add_argument("--topic", required=True, help="Investigation topic")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    parser.add_argument(
        "--db-path",
        required=True,
        help="Explicit SQLite database path. Use a test DB first.",
    )
    args = parser.parse_args()

    db.DB_PATH = Path(args.db_path).resolve()

    try:
        db.initialize_db()

        summary = import_file(
            args.file,
            args.topic,
            args.start_date,
            args.end_date,
        )

        output_path = Path("exports") / (
            f"import_summary_{summary['investigation_id']}.json"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

        print("\nIMPORT SUMMARY")
        print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
        print(f"\nSummary file: {output_path.resolve()}")

        if summary["rejected_records"] or summary["persistence_errors"]:
            return 1

        return 0

    except Exception as error:
        print(f"IMPORT FAILED: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
