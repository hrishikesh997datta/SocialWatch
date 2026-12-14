
import sys
import tempfile
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import database.db as db

from collectors.synthetic_generator import generate_demo_data
from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)
from database.repository import save_collection


# Generate deterministic synthetic data.
data = generate_demo_data(
    "Acme Bank",
    date(2026, 12, 1),
    date(2026, 12, 10),
    seed=42
)

source_post = next(
    post for post in data["posts"]
    if post["platform"].lower() == "x"
)

post = CollectedPost(
    platform="x",
    external_post_id=source_post["external_post_id"],
    external_account_id=source_post["external_account_id"],
    username=source_post["username"],
    text=source_post["text"],
    published_at=source_post["published_at"],
    post_url=source_post["url"],
    source_type="synthetic"
)


def create_collection():
    request = CollectionRequest(
        topic="Acme Bank",
        keywords=["Acme Bank"],
        start_date="2026-12-01",
        end_date="2026-12-10",
        platform="x"
    )

    result = CollectionResult(
        platform="x",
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
            WHERE platform = 'x'
              AND external_post_id = ?
        """, (post.external_post_id,)).fetchone()[0]

        link_count = connection.execute("""
            SELECT COUNT(*)
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE p.platform = 'x'
              AND p.external_post_id = ?
        """, (post.external_post_id,)).fetchone()[0]

        return post_count, link_count

    finally:
        connection.close()


print("\n===== SYNTHETIC GLOBAL DEDUP TEST =====")

original_db_path = db.DB_PATH

try:
    with tempfile.TemporaryDirectory() as temp_dir:

        db.DB_PATH = Path(temp_dir) / "synthetic_dedup_test.sqlite3"
        db.initialize_db()

        first = create_collection()
        second = create_collection()

        print("First collection:", first)
        print("Second collection:", second)

        rows, links = get_counts()

        print("Post records:", rows)
        print("Investigation links:", links)

        if (
            rows == 1
            and links == 2
            and first.get("posts_saved") == 1
            and second.get("posts_reused") == 1
        ):
            print("\nPASS: New synthetic IDs are globally deduplicated.")
        else:
            print("\nFAIL: Unexpected synthetic deduplication result.")

finally:
    db.DB_PATH = original_db_path
