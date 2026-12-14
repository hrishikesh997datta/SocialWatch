
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)
from database import db
from database.repository import save_collection


def create_request(topic):
    return CollectionRequest(
        topic=topic,
        keywords=["Acme Bank"],
        start_date="2026-12-01",
        end_date="2026-12-11",
        platform="x"
    )


def create_result(text):
    post = CollectedPost(
        platform="x",
        external_post_id="SIM-POST-COLLISION-TEST",
        external_account_id="COLLISION-TEST-ACCOUNT",
        username="collision_test_user",
        text=text,
        published_at="2026-12-05T10:00:00+00:00",
        post_url="https://demo.socialwatch.local/x/COLLISION-TEST",
        source_type="synthetic"
    )

    return CollectionResult(
        platform="x",
        status="completed",
        posts=[post]
    )


original_db_path = db.DB_PATH

try:
    with tempfile.TemporaryDirectory() as temp_dir:

        db.DB_PATH = Path(temp_dir) / "collision_test.sqlite3"
        db.initialize_db()

        first = save_collection(
            create_request("Collision Test A"),
            create_result("Original synthetic post content.")
        )

        second = save_collection(
            create_request("Collision Test B"),
            create_result("Different synthetic post content.")
        )

        connection = db.get_connection()

        try:
            rows = connection.execute("""
                SELECT post_id, text
                FROM posts
                WHERE platform = 'x'
                  AND external_post_id = ?
                ORDER BY post_id
            """, ("SIM-POST-COLLISION-TEST",)).fetchall()

            print("\n===== ID COLLISION ISOLATION TEST =====")
            print("First collection:", first)
            print("Second collection:", second)
            print("Database post records:", len(rows))

            for row in rows:
                print(
                    "Post ID:", row["post_id"],
                    "| Text:", row["text"]
                )

        finally:
            connection.close()

finally:
    db.DB_PATH = original_db_path

print("\nTemporary database test completed.")
