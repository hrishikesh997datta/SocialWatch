
import tempfile
from pathlib import Path

from collectors.base_collector import CollectionRequest
from collectors.telegram_collector import TelegramCollector
from collectors.x_collector import XCollector
from collectors.youtube_collector import YouTubeCollector

from database import db
from database.repository import save_collection


START_DATE = "2026-12-01"
END_DATE = "2026-12-13"


def build_request(platform, sources, keywords, regex_patterns):
    return CollectionRequest(
        platform=platform,
        topic="Cybersecurity Threat Monitoring",
        start_date=START_DATE,
        end_date=END_DATE,
        sources=sources,
        keywords=keywords,
        regex_patterns=regex_patterns,
        collection_mode="targeted",
    )


def validate_result(platform, result):
    print(f"\n{platform.upper()} STATUS:", result.status)
    print(f"{platform.upper()} POSTS:", len(result.posts))
    print(f"{platform.upper()} ERRORS:", result.errors)

    if result.status != "completed":
        raise RuntimeError(
            f"{platform} collection did not complete successfully."
        )

    if not result.posts:
        raise RuntimeError(
            f"{platform} returned no posts. Integration test stopped."
        )

    for post in result.posts:
        assert post.platform == platform
        assert post.external_post_id
        assert post.text.strip()


def main():
    original_db_path = db.DB_PATH

    with tempfile.TemporaryDirectory() as temp_dir:
        db.DB_PATH = Path(temp_dir) / "cross_platform_test.db"

        try:
            db.initialize_db()

            results = []

            # -------------------------------------------------
            # 1. TELEGRAM - LIVE COLLECTION
            # -------------------------------------------------
            telegram_request = build_request(
                platform="telegram",
                sources=["@thehackernews"],
                keywords=["ransomware", "malware", "phishing"],
                regex_patterns=[
                    r"data\s+breach",
                    r"zero[- ]day",
                ],
            )

            telegram_collector = TelegramCollector(
                batch_size=50,
                max_messages=100,
            )

            print("\n========== TELEGRAM COLLECTION ==========")

            telegram_result = telegram_collector.collect(
                telegram_request
            )

            validate_result("telegram", telegram_result)

            results.append(
                (telegram_request, telegram_result)
            )

            # -------------------------------------------------
            # 2. X - SYNTHETIC COLLECTION
            # -------------------------------------------------
            x_request = build_request(
                platform="x",
                sources=["sim_user_g1_3"],
                keywords=["banking"],
                regex_patterns=[
                    r"financial\s+(crisis|position)"
                ],
            )

            x_collector = XCollector(seed=42)

            print("\n========== X COLLECTION ==========")

            x_result = x_collector.collect(x_request)

            validate_result("x", x_result)

            results.append((x_request, x_result))

            # -------------------------------------------------
            # 3. YOUTUBE - SYNTHETIC COLLECTION
            # -------------------------------------------------
            youtube_request = build_request(
                platform="youtube",
                sources=["SIM-YT-CHANNEL-001"],
                keywords=[],
                regex_patterns=[
                    r"financial\s+(challenges|stability)"
                ],
            )

            youtube_collector = YouTubeCollector(seed=42)

            print("\n========== YOUTUBE COLLECTION ==========")

            youtube_result = youtube_collector.collect(
                youtube_request
            )

            validate_result("youtube", youtube_result)

            results.append(
                (youtube_request, youtube_result)
            )

            # -------------------------------------------------
            # 4. SAVE ALL THREE PLATFORM RESULTS
            # -------------------------------------------------
            print("\n========== DATABASE SAVING ==========")

            for request, result in results:
                summary = save_collection(request, result)

                print(f"\n{request.platform.upper()} SAVE:")
                print(summary)

                if summary["errors"]:
                    raise RuntimeError(
                        f"{request.platform} database errors: "
                        f"{summary['errors']}"
                    )

            # -------------------------------------------------
            # 5. CROSS-PLATFORM DATABASE VERIFICATION
            # -------------------------------------------------
            connection = db.get_connection()

            try:
                platform_rows = connection.execute("""
                    SELECT
                        platform,
                        COUNT(*) AS post_count,
                        COUNT(DISTINCT external_post_id) AS unique_ids
                    FROM posts
                    GROUP BY platform
                    ORDER BY platform
                """).fetchall()

                account_rows = connection.execute("""
                    SELECT
                        platform,
                        COUNT(*) AS account_count
                    FROM accounts
                    GROUP BY platform
                    ORDER BY platform
                """).fetchall()

                investigation_rows = connection.execute("""
                    SELECT
                        investigation_id,
                        topic,
                        platforms,
                        status
                    FROM investigations
                    ORDER BY investigation_id
                """).fetchall()

                link_count = connection.execute("""
                    SELECT COUNT(*)
                    FROM investigation_posts
                """).fetchone()[0]

                total_posts = connection.execute("""
                    SELECT COUNT(*)
                    FROM posts
                """).fetchone()[0]

                print("\n========== CROSS-PLATFORM DATABASE ==========")

                print("\nPOSTS BY PLATFORM:")
                for row in platform_rows:
                    print(
                        row["platform"],
                        "posts:", row["post_count"],
                        "unique IDs:", row["unique_ids"],
                    )

                    assert row["post_count"] == row["unique_ids"]

                print("\nACCOUNTS BY PLATFORM:")
                for row in account_rows:
                    print(
                        row["platform"],
                        "accounts:", row["account_count"],
                    )

                print("\nINVESTIGATIONS:")
                for row in investigation_rows:
                    print(
                        "ID:", row["investigation_id"],
                        "| Topic:", row["topic"],
                        "| Platform:", row["platforms"],
                        "| Status:", row["status"],
                    )

                print("\nTOTAL POSTS:", total_posts)
                print("INVESTIGATION LINKS:", link_count)

                stored_platforms = {
                    row["platform"] for row in platform_rows
                }

                assert stored_platforms == {
                    "telegram", "x", "youtube"
                }, "One or more platforms are missing."

                assert total_posts == sum(
                    len(result.posts)
                    for _, result in results
                ), "Stored post count does not match collected posts."

                assert len(investigation_rows) == 3, (
                    "Expected one investigation per platform."
                )

                assert link_count == total_posts, (
                    "Investigation links do not match stored posts."
                )

                print(
                    "\nSUCCESS: Cross-platform integration "
                    "and database checks passed."
                )

            finally:
                connection.close()

        finally:
            db.DB_PATH = original_db_path


if __name__ == "__main__":
    main()
