
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)

import database.db as db
from database.repository import save_collection


def create_request(topic):
    return CollectionRequest(
        topic=topic,
        keywords=["Acme Bank"],
        start_date="2026-12-01",
        end_date="2026-12-11",
        platform="telegram"
    )


def create_result():
    post = CollectedPost(
        platform="telegram",
        external_post_id="DEDUP-TEST-001",
        external_account_id="DEDUP-ACCOUNT-001",
        username="dedup_test_user",
        text="Acme Bank service update for deduplication testing.",
        published_at="2026-12-05T10:00:00+00:00",
        post_url="https://t.me/demo/DEDUP-TEST-001",
        source_type="live"
    )

    return CollectionResult(
        platform="telegram",
        status="completed",
        posts=[post]
    )


def get_counts():
    connection = db.get_connection()

    try:
        post_count = connection.execute("""
            SELECT COUNT(*)
            FROM posts
            WHERE platform = 'telegram'
              AND external_post_id = 'DEDUP-TEST-001'
        """).fetchone()[0]

        link_count = connection.execute("""
            SELECT COUNT(*)
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE p.platform = 'telegram'
              AND p.external_post_id = 'DEDUP-TEST-001'
        """).fetchone()[0]

        return post_count, link_count

    finally:
        connection.close()


print("\n===== GLOBAL DEDUPLICATION TEST =====")

original_db_path = db.DB_PATH

try:
    with tempfile.TemporaryDirectory() as temp_dir:

        test_db_path = Path(temp_dir) / "global_dedup_test.sqlite3"
        db.DB_PATH = test_db_path

        db.initialize_db()

        # First collection.
        result1 = save_collection(
            create_request("Deduplication Test 1"),
            create_result()
        )

        print("\nFirst collection:")
        print(result1)

        # Second collection of the same post.
        result2 = save_collection(
            create_request("Deduplication Test 2"),
            create_result()
        )

        print("\nSecond collection:")
        print(result2)

        post_count, link_count = get_counts()

        print("\nDatabase verification:")
        print("Post records:", post_count)
        print("Investigation links:", link_count)

        if (
            post_count == 1
            and link_count == 2
            and result1.get("posts_saved") == 1
            and result2.get("posts_reused") == 1
        ):
            print("\nPASS: Global deduplication works.")
        else:
            print("\nFAIL: Unexpected post or relationship count.")

finally:
    db.DB_PATH = original_db_path
