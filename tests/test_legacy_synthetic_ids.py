
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)
from database.db import get_connection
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
        external_post_id="SIM-POST-0003",
        external_account_id="LEGACY-TEST-ACCOUNT",
        username="legacy_test_user",
        text=text,
        published_at="2026-12-05T10:00:00+00:00",
        post_url="https://demo.socialwatch.local/x/SIM-POST-0003",
        source_type="synthetic"
    )

    return CollectionResult(
        platform="x",
        status="completed",
        posts=[post]
    )


print("\n===== LEGACY SYNTHETIC ID TEST =====")

result1 = save_collection(
    create_request("Legacy Test A"),
    create_result("First synthetic dataset content.")
)

result2 = save_collection(
    create_request("Legacy Test B"),
    create_result("Different synthetic dataset content.")
)

with get_connection() as connection:

    rows = connection.execute("""
        SELECT post_id, investigation_id, text
        FROM posts
        WHERE platform = 'x'
          AND external_post_id = 'SIM-POST-0003'
          AND investigation_id IN (?, ?)
        ORDER BY investigation_id
    """, (
        result1["investigation_id"],
        result2["investigation_id"]
    )).fetchall()

    print("First collection:", result1)
    print("Second collection:", result2)
    print("Records created:", len(rows))

    for row in rows:
        print(
            "Post ID:", row["post_id"],
            "| Investigation:", row["investigation_id"],
            "| Text:", row["text"]
        )

    if len(rows) == 2 and rows[0]["text"] != rows[1]["text"]:
        print("\nPASS: Legacy synthetic records remain separate.")
    else:
        print("\nFAIL: Legacy synthetic records were incorrectly merged.")
