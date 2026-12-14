"""
SocialWatch - Interactive Telegram Collection Runner

Collects matching public Telegram channel messages using the shared
CollectionRequest model and saves the results to the SocialWatch database.

Run from the project root:
    python tests\\run_telegram_collection.py
"""

import asyncio
import sys
from pathlib import Path


# Ensure the project root is importable when this file is run directly.
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from collectors.base_collector import CollectionRequest
from collectors.telegram_collector import TelegramCollector
from database.db import initialize_db
from database.repository import save_collection


DEFAULT_BATCH_SIZE = 100
DEFAULT_MAX_MESSAGES = 1000


def split_csv(value):
    """Split comma-separated input and remove empty/duplicate values."""
    return list(dict.fromkeys(
        item.strip()
        for item in value.split(",")
        if item.strip()
    ))


def split_patterns(value):
    """Split semicolon-separated regex patterns."""
    return list(dict.fromkeys(
        item.strip()
        for item in value.split(";")
        if item.strip()
    ))


def display_collection_configuration(request):
    print("\n===== COLLECTION CONFIGURATION =====")
    print(f"Investigation topic: {request.topic}")
    print("\nTelegram channels:")
    for channel in request.sources:
        print(f"- {channel}")

    print("\nKeywords:")
    if request.keywords:
        for keyword in request.keywords:
            print(f"- {keyword}")
    else:
        print("None")

    print("\nRegex patterns:")
    if request.regex_patterns:
        for pattern in request.regex_patterns:
            print(f"- {pattern}")
    else:
        print("None")

    print("\nMatching logic: KEYWORD OR REGEX")
    print(f"Date range: {request.start_date} to {request.end_date}")
    print(f"Collection mode: {request.collection_mode}")
    print(f"Batch size: {DEFAULT_BATCH_SIZE}")
    print(
        "Maximum messages examined per channel: "
        f"{DEFAULT_MAX_MESSAGES}"
    )
    print("Media downloads: Disabled")


def display_collection_results(result):
    print("\n===== OVERALL COLLECTION RESULTS =====")
    print(f"Platform: {result.platform.title()}")
    print(f"Status: {result.status}")
    print(f"Total matching posts: {result.collected_count}")
    print(f"Collection errors: {result.error_count}")

    print("\n===== CHANNEL-WISE RESULTS =====")
    channel_stats = getattr(result, "channel_stats", {})

    if not channel_stats:
        print("No channel statistics available.")

    total_scanned = 0
    total_keyword = 0
    total_regex = 0
    total_both = 0

    for channel, stats in channel_stats.items():
        scanned = stats.get("scanned", 0)
        matched = stats.get("matched", 0)
        keyword = stats.get("keyword_matches", 0)
        regex = stats.get("regex_matches", 0)
        both = stats.get("both_matches", 0)

        total_scanned += scanned
        total_keyword += keyword
        total_regex += regex
        total_both += both

        print(f"\nChannel: {channel}")
        print(f"Messages examined: {scanned}")
        print(f"Matching posts: {matched}")
        print(f"Keyword-only matches: {keyword}")
        print(f"Regex-only matches: {regex}")
        print(f"Both keyword and regex: {both}")

        channel_errors = stats.get("errors", [])
        if channel_errors:
            print("Channel errors:")
            for error in channel_errors:
                print(f"- {error}")

    print("\n===== COMBINED MATCH SUMMARY =====")
    print(f"Total messages examined: {total_scanned}")
    print(f"Keyword-only matches: {total_keyword}")
    print(f"Regex-only matches: {total_regex}")
    print(f"Both keyword and regex: {total_both}")

    if result.errors:
        print("\n===== COLLECTION ERRORS =====")
        for error in result.errors:
            print(f"- {error}")


def main():
    print("\n===== SOCIALWATCH TELEGRAM INVESTIGATION =====")

    channels = split_csv(input(
        "\nEnter public Telegram channels separated by commas: "
    ).strip())

    topic = input("Enter investigation topic: ").strip()

    keywords_input = input(
        "Enter keywords separated by commas (optional): "
    ).strip()
    keywords = split_csv(keywords_input)

    print("\nEnter regex patterns separated by semicolons.")
    print(r"Example: [\w.+-]+@[\w.-]+\.[A-Za-z]{2,}; \bcredential\b")
    regex_input = input("Regex patterns (optional): ").strip()
    regex_patterns = split_patterns(regex_input)

    start_date = input("Enter start date (YYYY-MM-DD): ").strip()
    end_date = input("Enter end date (YYYY-MM-DD): ").strip()

    if not channels:
        print("At least one public Telegram channel is required.")
        return

    if not keywords and not regex_patterns:
        print("Provide at least one keyword or regex pattern.")
        return

    request = CollectionRequest(
        topic=topic,
        keywords=keywords,
        start_date=start_date,
        end_date=end_date,
        platform="telegram",
        regex_patterns=regex_patterns,
        collection_mode="targeted",
        sources=channels,
    )

    try:
        request.validate()
    except (ValueError, TypeError) as error:
        print(f"\nInvalid collection request: {error}")
        return

    display_collection_configuration(request)

    confirmation = input(
        "\nProceed with this public-source collection? (yes/no): "
    ).strip().lower()

    if confirmation != "yes":
        print("Collection cancelled.")
        return

    print("\nInitialising SocialWatch database...")
    initialize_db()

    collector = TelegramCollector(
        batch_size=DEFAULT_BATCH_SIZE,
        max_messages=DEFAULT_MAX_MESSAGES,
    )

    print("\nStarting Telegram collection...")

    try:
        # Sources are now carried by CollectionRequest; no separate
        # channels argument is needed.
        result = asyncio.run(collector.collect_async(request))
    except KeyboardInterrupt:
        print("\nCollection interrupted by user.")
        return
    except Exception as error:
        print(
            "\nUnexpected collection failure: "
            f"{type(error).__name__}: {error}"
        )
        return

    display_collection_results(result)

    if result.status == "failed":
        print("\nCollection failed. No investigation was saved.")
        return

    print("\nSaving collection to SocialWatch database...")

    try:
        save_summary = save_collection(request, result)
    except Exception as error:
        print(
            "\nDatabase save failed: "
            f"{type(error).__name__}: {error}"
        )
        return

    print("\n===== DATABASE SAVE SUMMARY =====")
    print(f"Investigation ID: {save_summary.get('investigation_id')}")
    print(f"Accounts saved: {save_summary.get('accounts_saved', 0)}")
    print(f"Posts saved: {save_summary.get('posts_saved', 0)}")
    print(f"Posts reused: {save_summary.get('posts_reused', 0)}")
    print(f"Posts skipped: {save_summary.get('posts_skipped', 0)}")

    save_errors = save_summary.get("errors", [])
    if save_errors:
        print("Database save errors:")
        for error in save_errors:
            print(f"- {error}")

    print("\nTelegram investigation finished.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
