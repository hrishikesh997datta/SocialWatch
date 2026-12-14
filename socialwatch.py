from pathlib import Path
from datetime import datetime, date

from database import db, repository
from collectors.base_collector import CollectionRequest, CollectionResult
from collectors.telegram_collector import TelegramCollector
from collectors.x_collector import XCollector
from collectors.youtube_collector import YouTubeCollector
from collectors.synthetic_generator import generate_demo_data as generate_x_demo_data
from collectors.youtube_synthetic_generator import generate_demo_data as generate_youtube_demo_data
from collectors.file_importer import import_file
from processing.hybrid_search import fetch_investigation_posts
from processing.cross_language_search import run_cross_language_search

BASE_DIR = Path(__file__).resolve().parent
DEMO_DIR = BASE_DIR / "demo_runtime"
DEMO_DB = DEMO_DIR / "socialwatch_demo.db"


def configure_demo_database():
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    db.DB_PATH = DEMO_DB
    db.initialize_db()


def ask_date(prompt):
    while True:
        value = input(prompt).strip()
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return value
        except ValueError:
            print("Enter date in YYYY-MM-DD format.")


def ask_list(prompt):
    value = input(prompt).strip()
    return [item.strip() for item in value.split(",") if item.strip()]


def ask_regex_list(prompt):
    value = input(prompt).strip()
    return [item.strip() for item in value.split(";") if item.strip()]


def collect_inputs():
    print("\n========== SOCIALWATCH INVESTIGATION ==========\n")

    topic = input("Investigation topic/entity: ").strip()
    while not topic:
        print("Topic cannot be empty.")
        topic = input("Investigation topic/entity: ").strip()

    keywords = ask_list("Keywords (comma-separated): ")

    regex_patterns = ask_regex_list(
        "Regex patterns (semicolon-separated, optional): "
    )

    while True:
        start_date = ask_date("Start date (YYYY-MM-DD): ")
        end_date = ask_date("End date (YYYY-MM-DD): ")
        if end_date >= start_date:
            break
        print("End date cannot be earlier than start date.")

    print("\nSelect collection mode:")
    print("1. Telegram Live")
    print("2. Synthetic X and YouTube")
    print("3. Telegram Live + Synthetic X and YouTube")
    print("4. Import CSV/JSON dataset")

    while True:
        mode = input("Enter choice (1-4): ").strip()
        if mode in {"1", "2", "3", "4"}:
            break
        print("Invalid choice.")

    config = {
        "topic": topic,
        "keywords": keywords,
        "regex_patterns": regex_patterns,
        "start_date": start_date,
        "end_date": end_date,
        "mode": mode,
    }

    if mode in {"1", "3"}:
        config["telegram_channels"] = ask_list(
            "Public Telegram channel usernames (without @): "
        )

        while not config["telegram_channels"]:
            print("At least one channel is required.")
            config["telegram_channels"] = ask_list(
                "Public Telegram channel usernames (without @): "
            )

        while True:
            try:
                limit = int(input("Maximum messages per channel (1-1000): "))
                if 1 <= limit <= 1000:
                    config["max_messages"] = limit
                    break
                print("Enter a number between 1 and 1000.")
            except ValueError:
                print("Enter a valid whole number.")

    if mode == "4":
        config["input_file"] = input(
            "CSV/JSON file path: "
        ).strip()

    return config


def run_telegram_investigation(config):
    channels = config["telegram_channels"]

    request = CollectionRequest(
        topic=config["topic"],
        keywords=config["keywords"],
        start_date=config["start_date"],
        end_date=config["end_date"],
        platform="telegram",
        regex_patterns=config["regex_patterns"],
        collection_mode="targeted",
        sources=channels,
        max_sources=min(100, max(1, len(channels))),
    )

    investigation_id = repository.create_investigation(
        topic=config["topic"],
        start_date=config["start_date"],
        end_date=config["end_date"],
        platforms=["telegram"],
    )

    print(f"\nInvestigation ID: {investigation_id}")
    print("\nStarting Telegram Live collection...")

    try:
        collector = TelegramCollector(
            max_messages=config["max_messages"]
        )
        result = collector.collect(request, channels=channels)

    except Exception as error:
        result = CollectionResult(
            platform="telegram",
            status="failed",
            errors=[f"{type(error).__name__}: {error}"],
        )

    try:
        save_summary = repository.add_collection_to_investigation(
            investigation_id, request, result
        )
        print("\nCollection persistence:")
        print(save_summary)

    except Exception as error:
        result.status = "completed_with_errors"
        result.errors.append(f"Persistence error: {error}")

    final_status = repository.finalize_investigation(
        investigation_id, {"telegram": result}
    )

    print("\n========== COLLECTION SUMMARY ==========")
    print("Investigation ID:", investigation_id)
    print("Collection status:", result.status)
    print("Messages collected:", result.collected_count)
    print("Collection errors:", result.error_count)
    print("Investigation status:", final_status)
    print("Database:", DEMO_DB)

    if result.errors:
        print("\nErrors:")
        for error in result.errors:
            print("-", error)


def run_file_import(config):
    print("\nStarting CSV/JSON import...")

    result = import_file(
        file_path=config["input_file"],
        topic=config["topic"],
        start_date_text=config["start_date"],
        end_date_text=config["end_date"],
    )

    print("\n========== IMPORT SUMMARY ==========")
    print("Investigation ID:", result["investigation_id"])
    print("Topic:", result["topic"])
    print("Platforms:", result["platforms"])
    print("Input records:", result["input_records"])
    print("Valid records:", result["valid_records"])
    print("Posts saved:", result["posts_saved"])
    print("Posts reused:", result["posts_reused"])
    print("Posts skipped:", result["posts_skipped"])
    print("Outside date range:", result["outside_date_range"])
    print("Rejected records:", result["rejected_records"])
    print("Persistence errors:", result["persistence_errors"])

    print("\nInvestigation status: imported and finalized")
    print("Database:", DEMO_DB)

    if result["rejected_rows"]:
        print("\nRejected records:")
        for item in result["rejected_rows"]:
            print(item)


def main():
    configure_demo_database()

    print("\n========== SOCIALWATCH ==========")
    print("Demo database:", DEMO_DB)
    print("Original socialwatch.db will not be used.")

    print("\nSelect workflow:")
    print("1-4. Existing collection and import workflows")
    print("5. Cross-Language Search")
    print(
        "C. Open collection/import menu "
        "(Telegram Live, synthetic X/YouTube, combined collection, CSV/JSON import)"
    )

    action = input("Enter choice (5 or C): ").strip().lower()

    if action == "5":
        run_cross_language_investigation()
        return

    if action not in {"c", "1", "2", "3", "4"}:
        print("Invalid choice.")
        return

    config = collect_inputs()

    print("\n========== INPUT SUMMARY ==========")
    for key, value in config.items():
        print(f"{key}: {value}")

    if config["mode"] == "1":
        run_telegram_investigation(config)

    elif config["mode"] == "2":
        run_synthetic_investigation(config)

    elif config["mode"] == "3":
        run_combined_investigation(config)

    elif config["mode"] == "4":
        run_file_import(config)


def run_cross_language_investigation():
    print("\n========== CROSS-LANGUAGE SEARCH ==========")

    while True:
        try:
            investigation_id = int(input("Investigation ID: ").strip())
            if investigation_id > 0:
                break
            print("Enter a positive investigation ID.")
        except ValueError:
            print("Enter a valid numeric investigation ID.")

    query = input("Search query (any language): ").strip()

    if not query:
        print("Search query cannot be empty.")
        return

    posts = fetch_investigation_posts(investigation_id)

    if not posts:
        print(
            f"No posts found for investigation {investigation_id} "
            "in the demo database."
        )
        return

    print(f"\nPosts available for search: {len(posts)}")
    print("Running cross-language semantic search...")

    results = run_cross_language_search(posts, query)

    print("\n========== SEARCH RESULTS ==========")
    print("Investigation ID:", investigation_id)
    print("Query:", query)
    print("Matches:", len(results))

    for index, result in enumerate(results, start=1):
        print(f"\n--- Result {index} ---")
        print("Platform:", result.get("platform"))
        print("Username:", result.get("username"))
        print("Published:", result.get("published_at"))
        print("Similarity:", result.get("semantic_similarity"))
        print("Source type:", result.get("source_type"))
        print("Text:", result.get("text"))
        print("URL:", result.get("url"))


def run_synthetic_investigation(config):
    print("\n========== SYNTHETIC X + YOUTUBE COLLECTION ==========")

    start = datetime.strptime(config["start_date"], "%Y-%m-%d").date()
    end = datetime.strptime(config["end_date"], "%Y-%m-%d").date()

    x_data = generate_x_demo_data(
        config["topic"], start, end, seed=42
    )

    youtube_data = generate_youtube_demo_data(
        config["topic"], config["start_date"],
        config["end_date"], seed=42
    )

    x_accounts = [
        account["external_account_id"]
        for account in x_data["accounts"]
        if str(account.get("platform", "")).lower() == "x"
    ]

    youtube_channels = [
        channel["channel_id"]
        for channel in youtube_data["channels"]
    ]

    if not x_accounts or not youtube_channels:
        print("Synthetic source generation failed. No investigation created.")
        return

    print("Synthetic X accounts selected:", len(x_accounts))
    print("Synthetic YouTube channels selected:", len(youtube_channels))

    platforms = ["x", "youtube"]

    investigation_id = repository.create_investigation(
        config["topic"], config["start_date"],
        config["end_date"], platforms
    )

    print("\nInvestigation ID:", investigation_id)

    results = {}

    requests = {
        "x": CollectionRequest(
            topic=config["topic"],
            keywords=config["keywords"],
            start_date=config["start_date"],
            end_date=config["end_date"],
            platform="x",
            regex_patterns=config["regex_patterns"],
            collection_mode="targeted",
            sources=x_accounts,
            max_sources=len(x_accounts),
        ),

        "youtube": CollectionRequest(
            topic=config["topic"],
            keywords=config["keywords"],
            start_date=config["start_date"],
            end_date=config["end_date"],
            platform="youtube",
            regex_patterns=config["regex_patterns"],
            collection_mode="targeted",
            sources=youtube_channels,
            max_sources=len(youtube_channels),
        ),
    }

    collectors = {
        "x": XCollector(),
        "youtube": YouTubeCollector(),
    }

    for platform in platforms:
        print(f"\nStarting {platform.upper()} synthetic collection...")

        try:
            result = collectors[platform].collect(requests[platform])

        except Exception as error:
            result = CollectionResult(
                platform=platform,
                status="failed",
                errors=[f"{type(error).__name__}: {error}"],
            )

        try:
            persistence = repository.add_collection_to_investigation(
                investigation_id, requests[platform], result
            )
            print("Persistence:", persistence)

        except Exception as error:
            result.status = "completed_with_errors"
            result.errors.append(f"Persistence error: {error}")

        results[platform] = result

    final_status = repository.finalize_investigation(
        investigation_id, results
    )

    print("\n========== OPTION 2 SUMMARY ==========")
    print("Investigation ID:", investigation_id)

    for platform, result in results.items():
        print(f"\nPlatform: {platform.upper()}")
        print("Source type: synthetic")
        print("Status:", result.status)
        print("Posts collected:", result.collected_count)
        print("Errors:", result.error_count)

        for error in result.errors:
            print("Error:", error)

    print("\nInvestigation status:", final_status)
    print("Database:", DEMO_DB)


def run_combined_investigation(config):
    """Run one investigation across live Telegram and synthetic X/YouTube."""

    print("\n========== COMBINED TELEGRAM + X + YOUTUBE COLLECTION ==========")

    channels = config["telegram_channels"]

    start = datetime.strptime(config["start_date"], "%Y-%m-%d").date()
    end = datetime.strptime(config["end_date"], "%Y-%m-%d").date()

    x_data = generate_x_demo_data(
        config["topic"], start, end, seed=42
    )

    youtube_data = generate_youtube_demo_data(
        config["topic"], config["start_date"],
        config["end_date"], seed=42
    )

    x_accounts = [
        account["external_account_id"]
        for account in x_data["accounts"]
        if str(account.get("platform", "")).lower() == "x"
    ]

    youtube_channels = [
        channel["channel_id"]
        for channel in youtube_data["channels"]
    ]

    if not channels:
        print("At least one Telegram channel is required.")
        return

    if not x_accounts or not youtube_channels:
        print("Synthetic source generation failed. No investigation created.")
        return

    print("Telegram live channels selected:", len(channels))
    print("Synthetic X accounts selected:", len(x_accounts))
    print("Synthetic YouTube channels selected:", len(youtube_channels))

    platforms = ["telegram", "x", "youtube"]

    investigation_id = repository.create_investigation(
        topic=config["topic"],
        start_date=config["start_date"],
        end_date=config["end_date"],
        platforms=platforms,
    )

    print("\nInvestigation ID:", investigation_id)

    requests = {
        "telegram": CollectionRequest(
            topic=config["topic"],
            keywords=config["keywords"],
            start_date=config["start_date"],
            end_date=config["end_date"],
            platform="telegram",
            regex_patterns=config["regex_patterns"],
            collection_mode="targeted",
            sources=channels,
            max_sources=min(100, len(channels)),
        ),

        "x": CollectionRequest(
            topic=config["topic"],
            keywords=config["keywords"],
            start_date=config["start_date"],
            end_date=config["end_date"],
            platform="x",
            regex_patterns=config["regex_patterns"],
            collection_mode="targeted",
            sources=x_accounts,
            max_sources=len(x_accounts),
        ),

        "youtube": CollectionRequest(
            topic=config["topic"],
            keywords=config["keywords"],
            start_date=config["start_date"],
            end_date=config["end_date"],
            platform="youtube",
            regex_patterns=config["regex_patterns"],
            collection_mode="targeted",
            sources=youtube_channels,
            max_sources=len(youtube_channels),
        ),
    }

    results = {}

    for platform in platforms:
        print(f"\nStarting {platform.upper()} collection...")

        try:
            if platform == "telegram":
                collector = TelegramCollector(
                    max_messages=config["max_messages"]
                )

                result = collector.collect(
                    requests[platform], channels=channels
                )

            elif platform == "x":
                result = XCollector().collect(requests[platform])

            else:
                result = YouTubeCollector().collect(requests[platform])

        except Exception as error:
            result = CollectionResult(
                platform=platform,
                status="failed",
                errors=[f"{type(error).__name__}: {error}"],
            )

        try:
            persistence = repository.add_collection_to_investigation(
                investigation_id, requests[platform], result
            )

            print("Persistence:", persistence)

        except Exception as error:
            result.status = "completed_with_errors"
            result.errors.append(f"Persistence error: {error}")

        results[platform] = result

    final_status = repository.finalize_investigation(
        investigation_id, results
    )

    print("\n========== OPTION 3 SUMMARY ==========")
    print("Investigation ID:", investigation_id)

    for platform, result in results.items():
        source_type = "live" if platform == "telegram" else "synthetic"

        print(f"\nPlatform: {platform.upper()}")
        print("Source type:", source_type)
        print("Status:", result.status)
        print("Posts collected:", result.collected_count)
        print("Errors:", result.error_count)

        for error in result.errors:
            print("Error:", error)

    print("\nInvestigation status:", final_status)
    print("Database:", DEMO_DB)


if __name__ == "__main__":
    main()