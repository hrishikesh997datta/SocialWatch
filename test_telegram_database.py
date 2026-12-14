
import tempfile
from pathlib import Path

from collectors.telegram_collector import TelegramCollector
from collectors.base_collector import CollectionRequest
from database import db
from database.repository import save_collection


def main():
    original_db_path = db.DB_PATH

    with tempfile.TemporaryDirectory() as temp_dir:
        db.DB_PATH = Path(temp_dir) / "telegram_test.db"

        try:
            # Initialise isolated temporary database
            db.initialize_db()

            request = CollectionRequest(
                platform="telegram",
                topic="cybersecurity",
                start_date="2026-12-01",
                end_date="2026-12-13",
                sources=["@thehackernews", "@ctinow"],
                keywords=[
                    "ransomware",
                    "malware",
                    "phishing",
                    "vulnerability",
                    "exploit"
                ],
                regex_patterns=[
                    r"ransomware|data\s+breach",
                    r"zero[- ]day|zero[- ]click",
                    r"remote\s+code\s+execution"
                ]
            )

            collector = TelegramCollector(
                batch_size=50,
                max_messages=100
            )

            # STEP 1: Collect live Telegram posts
            print("\n========== TELEGRAM COLLECTION ==========")

            result = collector.collect(request)

            print("STATUS:", result.status)
            print("COLLECTED POSTS:", len(result.posts))
            print("COLLECTION ERRORS:", result.errors)

            if not result.posts:
                raise RuntimeError("No Telegram posts collected.")

            # STEP 2: Save first investigation
            print("\n========== FIRST DATABASE SAVE ==========")

            first_save = save_collection(request, result)

            print("FIRST SAVE:", first_save)

            if first_save["errors"]:
                raise RuntimeError(first_save["errors"])

            # STEP 3: Save the SAME result again.
            # This deliberately tests deduplication without
            # making another live Telegram API request.
            print("\n========== SECOND DATABASE SAVE ==========")

            second_save = save_collection(request, result)

            print("SECOND SAVE:", second_save)

            if second_save["errors"]:
                raise RuntimeError(second_save["errors"])

            # STEP 4: Verify database records
            connection = db.get_connection()

            try:
                posts = connection.execute("""
                    SELECT COUNT(*)
                    FROM posts
                    WHERE platform = 'telegram'
                """).fetchone()[0]

                accounts = connection.execute("""
                    SELECT COUNT(*)
                    FROM accounts
                    WHERE platform = 'telegram'
                """).fetchone()[0]

                links = connection.execute("""
                    SELECT COUNT(*)
                    FROM investigation_posts ip
                    JOIN posts p ON p.post_id = ip.post_id
                    WHERE p.platform = 'telegram'
                """).fetchone()[0]

                investigations = connection.execute("""
                    SELECT COUNT(*)
                    FROM investigations
                """).fetchone()[0]

                distinct_post_ids = connection.execute("""
                    SELECT COUNT(DISTINCT external_post_id)
                    FROM posts
                    WHERE platform = 'telegram'
                """).fetchone()[0]

                print("\n========== DATABASE VERIFICATION ==========")
                print("TELEGRAM POSTS:", posts)
                print("TELEGRAM ACCOUNTS:", accounts)
                print("DISTINCT POST IDS:", distinct_post_ids)
                print("INVESTIGATION LINKS:", links)
                print("INVESTIGATIONS:", investigations)

            finally:
                connection.close()

            # STEP 5: Assertions
            assert posts == len(result.posts), (
                "Unexpected Telegram post count."
            )

            assert posts == distinct_post_ids, (
                "Duplicate external Telegram post IDs detected."
            )

            assert investigations == 2, (
                "Expected two investigations."
            )

            assert links == posts * 2, (
                "Expected every post to be linked to both investigations."
            )

            assert second_save["posts_reused"] == len(result.posts), (
                "Second save did not reuse all existing posts."
            )

            assert second_save["posts_saved"] == 0, (
                "Second save unexpectedly inserted duplicate posts."
            )

            print("\nSUCCESS: Telegram SQLite persistence test passed.")

        finally:
            db.DB_PATH = original_db_path


if __name__ == "__main__":
    main()
