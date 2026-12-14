
"""
SocialWatch - Interactive X Synthetic Collection Runner

Important:
- Uses locally generated synthetic X posts only.
- Does NOT connect to X or retrieve real posts.
- Supports targeted account selection using usernames or account IDs.
- Supports runtime topic, keywords, regex patterns and date range.
- Saves standardised results through the existing SQLite repository.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from collectors.x_collector import XCollector
from collectors.base_collector import CollectionRequest
from database.db import initialize_db
from database.repository import save_collection


def split_comma_separated(value):
    """Split comma-separated input and remove empty/duplicate values."""
    return list(dict.fromkeys(
        item.strip()
        for item in value.split(",")
        if item.strip()
    ))


def split_regex_patterns(value):
    """
    Split regex patterns using semicolons.

    Semicolons are used because regex expressions can contain commas,
    for example {1,3}.
    """
    return list(dict.fromkeys(
        pattern.strip()
        for pattern in value.split(";")
        if pattern.strip()
    ))


def get_user_input():
    print("\n===== SOCIALWATCH X SYNTHETIC INVESTIGATION =====\n")
    print("NOTICE: This runner uses fictional sample posts.")
    print("It does not connect to X or collect real X content.\n")

    topic = input("Enter investigation topic: ").strip()

    print("\nEnter targeted X usernames or account IDs.")
    print("You can enter multiple values separated by commas.")
    print("Example: @sim_user_g1_3, SIM-X-G2-2")

    source_input = input("X accounts: ").strip()
    sources = split_comma_separated(source_input)

    keyword_input = input(
        "\nEnter keywords separated by commas (optional): "
    ).strip()
    keywords = split_comma_separated(keyword_input)

    print("\nEnter regex patterns separated by semicolons (optional).")
    print(
        r"Example: \bwithdraw\b; "
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    )
    regex_input = input("Regex patterns: ").strip()
    regex_patterns = split_regex_patterns(regex_input)

    start_date = input("\nEnter start date (YYYY-MM-DD): ").strip()
    end_date = input("Enter end date (YYYY-MM-DD): ").strip()

    return (
        topic,
        sources,
        keywords,
        regex_patterns,
        start_date,
        end_date,
    )


def display_collection_configuration(
    topic, sources, keywords, regex_patterns, start_date, end_date
):
    print("\n===== COLLECTION CONFIGURATION =====")
    print("Investigation topic:", topic)
    print("Platform: X")
    print("Collection mode: Targeted")
    print("Data source: SocialWatch synthetic generator")

    print("\nSelected X accounts:")
    for source in sources:
        print("-", source)
    if not sources:
        print("- None")

    print("\nKeywords:")
    for keyword in keywords:
        print("-", keyword)
    if not keywords:
        print("- None")

    print("\nRegex patterns:")
    for pattern in regex_patterns:
        print("-", pattern)
    if not regex_patterns:
        print("- None")

    print("\nMatching logic: KEYWORD OR REGEX")
    print("Date range:", start_date, "to", end_date)
    print("Live X API access: Disabled")
    print("Media downloads: Disabled")


def display_collection_results(result):
    stats = getattr(result, "match_stats", {})

    print("\n===== X SYNTHETIC COLLECTION RESULTS =====")
    print("Platform:", result.platform)
    print("Source: Synthetic sample data (not live X data)")
    print("Status:", result.status)
    print("Synthetic X posts available:", stats.get("synthetic_x_available", 0))
    print("Posts examined:", stats.get("scanned", 0))
    print("Matching posts:", result.collected_count)
    print("Collection errors:", result.error_count)

    print("\n===== MATCH SUMMARY =====")
    print("Keyword-only matches:", stats.get("keyword_only", 0))
    print("Regex-only matches:", stats.get("regex_only", 0))
    print("Both keyword and regex:", stats.get("both_matches", 0))

    print("\n===== MATCHED POST DETAILS =====")

    if not result.posts:
        print("No matching posts found.")

    for index, post in enumerate(result.posts, start=1):
        metadata = post.raw_metadata or {}

        print(f"\nPost {index}")
        print("Username:", post.username)
        print("Post ID:", post.external_post_id)
        print("Published:", post.published_at)
        print("URL:", post.post_url)
        print("Likes:", post.likes)
        print("Shares:", post.shares)
        print("Views:", post.views)
        print("Comments:", post.comments)
        print("Match type:", metadata.get("match_type"))
        print("Matched keywords:", metadata.get("keyword_matches", []))
        print("Matched regex patterns:", metadata.get("regex_matches", []))
        print("Source type:", post.source_type)
        print("Text:", post.text[:500])

    if result.errors:
        print("\n===== COLLECTION WARNINGS =====")
        for error in result.errors:
            print("-", error)


def display_database_results(summary):
    print("\n===== DATABASE RESULTS =====")
    print("Investigation ID:", summary["investigation_id"])
    print("New accounts saved:", summary["accounts_saved"])
    print("Posts saved:", summary["posts_saved"])
    print("Posts reused:", summary["posts_reused"])
    print("Duplicate posts skipped:", summary["posts_skipped"])

    if summary["errors"]:
        print("\nDatabase warnings/errors:")
        for error in summary["errors"]:
            print("-", error)


def main():
    try:
        (
            topic,
            sources,
            keywords,
            regex_patterns,
            start_date,
            end_date,
        ) = get_user_input()

        if not sources:
            raise ValueError(
                "Provide at least one X username or account ID."
            )

        if not keywords and not regex_patterns:
            raise ValueError(
                "Provide at least one keyword or regex pattern."
            )

        request = CollectionRequest(
            topic=topic,
            keywords=keywords,
            regex_patterns=regex_patterns,
            start_date=start_date,
            end_date=end_date,
            platform="x",
            collection_mode="targeted",
            sources=sources,
        )

        request.validate()

        display_collection_configuration(
            topic,
            sources,
            keywords,
            regex_patterns,
            start_date,
            end_date,
        )

        confirmation = input(
            "\nProceed with synthetic X collection? (yes/no): "
        ).strip().lower()

        if confirmation != "yes":
            print("Collection cancelled. No database changes made.")
            return

        print("\nInitialising SocialWatch database...")
        initialize_db()

        collector = XCollector(seed=42)

        print("\nGenerating and filtering synthetic X posts...")
        result = collector.collect(request)

        display_collection_results(result)

        if result.status == "failed":
            print("\nCollection failed. No investigation was saved.")
            return

        print("\nSaving collection to SocialWatch database...")
        summary = save_collection(request, result)
        display_database_results(summary)

        print("\nSocialWatch X synthetic collection process finished.")

    except ValueError as error:
        print("\nInput validation error:", error)

    except KeyboardInterrupt:
        print("\nCollection interrupted by user.")

    except Exception as error:
        print(
            "\nCollection failed:",
            type(error).__name__,
            str(error),
        )


if __name__ == "__main__":
    main()
