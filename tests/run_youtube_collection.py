
"""
SocialWatch - YouTube Targeted Collection Test Runner

Features:
- Targeted synthetic YouTube collection.
- Channel ID and handle selection.
- Keyword and regex filtering.
- User-defined date range.
- SQLite database persistence through the existing repository.

Uses synthetic data only. No YouTube API credentials required.
"""

import sys
from pathlib import Path

# ---------------------------------------------------------
# PROJECT PATH CONFIGURATION
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ---------------------------------------------------------
# IMPORTS
# ---------------------------------------------------------

from collectors.base_collector import CollectionRequest
from collectors.youtube_collector import YouTubeCollector

from database.db import initialize_db
from database.repository import save_collection


# ---------------------------------------------------------
# INPUT HELPERS
# ---------------------------------------------------------

def get_list(prompt):
    """Read comma-separated values from the user."""

    value = input(prompt).strip()

    if not value:
        return []

    return list(dict.fromkeys(
        item.strip()
        for item in value.split(",")
        if item.strip()
    ))


# ---------------------------------------------------------
# DISPLAY FUNCTIONS
# ---------------------------------------------------------

def display_collection_results(result):

    print("\n========================================")
    print(" COLLECTION SUMMARY")
    print("========================================")

    print("Platform:", result.platform)
    print("Status:", result.status)
    print("Videos collected:", result.collected_count)
    print("Collection errors:", result.error_count)

    print("\n========================================")
    print(" CHANNEL STATISTICS")
    print("========================================")

    if result.channel_stats:

        for username, stats in result.channel_stats.items():

            print(f"\nChannel: {username}")
            print("Channel ID:", stats["channel_id"])
            print("Display name:", stats["display_name"])
            print("Videos available:", stats["videos_available"])
            print("Videos examined:", stats["videos_examined"])
            print("Videos matched:", stats["videos_matched"])

    else:
        print("No channel statistics available.")

    print("\n========================================")
    print(" MATCHED VIDEO DETAILS")
    print("========================================")

    if not result.posts:
        print("No videos matched the supplied filters.")

    for index, post in enumerate(result.posts, start=1):

        print(f"\nVideo {index}")
        print("Video ID:", post.external_post_id)
        print("Channel:", post.username)
        print("Title:", post.raw_metadata.get("title"))
        print("Published:", post.published_at)
        print("Views:", post.views)
        print("Likes:", post.likes)
        print("Comments:", post.comments)
        print("Match type:", post.raw_metadata.get("match_type"))
        print("URL:", post.post_url)

    if result.errors:

        print("\n========================================")
        print(" COLLECTION ERRORS")
        print("========================================")

        for error in result.errors:
            print("-", error)


def display_database_results(summary):

    print("\n========================================")
    print(" DATABASE RESULTS")
    print("========================================")

    print("Investigation ID:", summary["investigation_id"])
    print("New accounts saved:", summary["accounts_saved"])
    print("Videos saved:", summary["posts_saved"])
    print("Duplicate videos skipped:", summary["posts_skipped"])

    if summary["errors"]:

        print("\nDatabase warnings/errors:")

        for error in summary["errors"]:
            print("-", error)


# ---------------------------------------------------------
# MAIN COLLECTION RUNNER
# ---------------------------------------------------------

def main():

    try:

        print("\n========================================")
        print(" SOCIALWATCH - YOUTUBE COLLECTION TEST")
        print("========================================")

        print("\nProject root:", PROJECT_ROOT)
        print("Data source: Synthetic YouTube dataset")
        print("Live YouTube API access: Disabled")

        # -------------------------------------------------
        # USER INPUT
        # -------------------------------------------------

        topic = input(
            "\nEnter investigation topic: "
        ).strip()

        if not topic:
            raise ValueError(
                "Investigation topic cannot be empty."
            )

        print("\nEnter YouTube channel IDs, handles or URLs.")
        print("Example: @sim_channel_001")
        print("Example: SIM-YT-CHANNEL-001")
        print("Separate multiple sources using commas.")

        sources = get_list("\nYouTube sources: ")

        if not sources:
            raise ValueError(
                "At least one YouTube source is required."
            )

        keywords = get_list(
            "\nKeywords (comma-separated, optional): "
        )

        regex_patterns = get_list(
            "Regex patterns (comma-separated, optional): "
        )

        start_date = input(
            "\nEnter start date (YYYY-MM-DD): "
        ).strip()

        end_date = input(
            "Enter end date (YYYY-MM-DD): "
        ).strip()

        # -------------------------------------------------
        # CREATE COLLECTION REQUEST
        # -------------------------------------------------

        request = CollectionRequest(
            topic=topic,
            keywords=keywords,
            regex_patterns=regex_patterns,
            start_date=start_date,
            end_date=end_date,
            platform="youtube",
            collection_mode="targeted",
            sources=sources,
        )

        request.validate()

        print("\n========================================")
        print(" COLLECTION CONFIGURATION")
        print("========================================")

        print("Topic:", request.topic)
        print("Platform:", request.platform)
        print("Mode:", request.collection_mode)
        print("Sources:", request.sources)
        print("Keywords:", request.keywords)
        print("Regex patterns:", request.regex_patterns)
        print("Date range:", request.start_date, "to", request.end_date)

        # -------------------------------------------------
        # USER CONFIRMATION
        # -------------------------------------------------

        confirmation = input(
            "\nProceed with collection and database saving? (yes/no): "
        ).strip().lower()

        if confirmation != "yes":

            print("\nCollection cancelled. No database changes made.")
            return

        # -------------------------------------------------
        # INITIALISE DATABASE
        # -------------------------------------------------

        print("\nInitialising SocialWatch database...")

        initialize_db()

        print("Database initialisation completed.")

        # -------------------------------------------------
        # RUN YOUTUBE COLLECTOR
        # -------------------------------------------------

        collector = YouTubeCollector(seed=42)

        print("\nStarting YouTube synthetic collection...")

        result = collector.collect(request)

        display_collection_results(result)

        # -------------------------------------------------
        # SAVE COLLECTION
        # -------------------------------------------------

        if result.status == "failed":

            print("\nCollection failed.")
            print("No investigation was saved.")
            return

        print("\nSaving collection to SocialWatch database...")

        summary = save_collection(request, result)

        display_database_results(summary)

        print("\n========================================")
        print(" YOUTUBE COLLECTION PROCESS COMPLETED")
        print("========================================")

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
