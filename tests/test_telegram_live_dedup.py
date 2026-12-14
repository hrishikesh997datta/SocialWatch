
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database.db as db

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)
from database.repository import save_collection


def run_collection():
    request = CollectionRequest(
        topic="Telegram Live Dedup Test",
        keywords=["Acme Bank"],
        start_date="2026-12-01",
        end_date="2026-12-11",
        platform="telegram"
    )

    post = CollectedPost(
        platform="telegram",
        external_post_id="LIVE-DEDUP-TEST-001",
        external_account_id="LIVE-DEDUP-ACCOUNT-001",
        username="live_dedup_test",
        text="Acme Bank Telegram live deduplication test.",
        published_at="2026-12-05T10:00:00+00:00",
        post_url="https://t.me/demo/LIVE-DEDUP-TEST-001",
        source_type="live"
    )

    result = CollectionResult(
        platform="telegram",
        status="completed",
        posts=[post]
    )

    return save_collection(request, result)


def get_counts():
    connection = db.get_connection()

    try:
        post_count = connection.execute("""
            SELECT COUNT(*)
            FROM posts
            WHERE platform = 'telegram'
              AND external_post_id = 'LIVE-DEDUP-TEST-001'
        """).fetchone()[0]

        link_count = connection.execute("""
            SELECT COUNT(*)
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE p.platform = 'telegram'
              AND p.external_post_id = 'LIVE-DEDUP-TEST-001'
        """).fetchone()[0]

        return post_count, link_count

    finally:
        connection.close()


print("\n===== TELEGRAM LIVE DEDUP TEST =====")

original_db_path = db.DB_PATH

try:
    with tempfile.TemporaryDirectory() as temp_dir:

        db.DB_PATH = Path(temp_dir) / "telegram_live_dedup_test.sqlite3"
        db.initialize_db()

        first = run_collection()
        second = run_collection()

        print("First collection:", first)
        print("Second collection:", second)

        post_count, link_count = get_counts()

        print("Post records:", post_count)
        print("Investigation links:", link_count)

        if (
            post_count == 1
            and link_count == 2
            and first.get("posts_saved") == 1
            and second.get("posts_reused") == 1
        ):
            print("\nPASS: Telegram Live global deduplication works.")
        else:
            print("\nFAIL: Telegram Live deduplication failed.")

finally:
    db.DB_PATH = original_db_path
