"""
Isolated integration test for SocialWatch unified investigations.

Run from the SocialWatch project root:
    python tests/test_unified_investigation.py

Uses a temporary SQLite database. Does not touch socialwatch.db.
"""

import json
import sqlite3
import tempfile
from pathlib import Path

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost,
)
import database.repository as repository


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = PROJECT_ROOT / "database" / "schema.sql"


def make_request(platform):
    return CollectionRequest(
        topic="Acme Bank service disruption",
        keywords=["Acme Bank"],
        start_date="2026-12-01",
        end_date="2026-12-13",
        platform=platform,
        collection_mode="targeted",
        sources=["test-source"],
    )


def make_result(platform):
    source_type = "live" if platform == "telegram" else "synthetic"
    post = CollectedPost(
        platform=platform,
        external_post_id=f"TEST-{platform.upper()}-001",
        external_account_id=f"TEST-ACCOUNT-{platform.upper()}",
        username=f"test_{platform}_account",
        display_name=f"Test {platform.title()} Account",
        text=f"Acme Bank service disruption test post from {platform}.",
        published_at="2026-12-10T10:00:00+00:00",
        post_url=None,
        source_type=source_type,
        raw_metadata={"test_record": True},
    )
    result = CollectionResult(
        platform=platform,
        status="completed",
        posts=[post],
    )
    result.update_counts()
    return result


def main():
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Database schema not found: {SCHEMA_PATH}")

    with tempfile.TemporaryDirectory(prefix="socialwatch_unified_") as temp_dir:
        db_path = Path(temp_dir) / "unified_test.db"

        # Create a fresh database using the project's real schema.
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        connection.commit()
        connection.close()

        # Redirect repository connections to the temporary database.
        def temporary_connection():
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn

        repository.get_connection = temporary_connection

        platforms = ["telegram", "x", "youtube"]
        investigation_id = repository.create_investigation(
            topic="Acme Bank service disruption",
            start_date="2026-12-01",
            end_date="2026-12-13",
            platforms=platforms,
        )

        results = {}

        for platform in platforms:
            request = make_request(platform)
            result = make_result(platform)
            results[platform] = result

            summary = repository.add_collection_to_investigation(
                investigation_id,
                request,
                result,
            )

            assert summary["investigation_id"] == investigation_id
            assert summary["posts_saved"] == 1, (
                f"{platform}: expected 1 saved post, got {summary}"
            )
            assert not summary["errors"], (
                f"{platform}: unexpected persistence errors: {summary['errors']}"
            )

        final_status = repository.finalize_investigation(
            investigation_id,
            results,
        )
        assert final_status == "completed", final_status

        connection = temporary_connection()
        try:
            investigation = connection.execute(
                """
                SELECT investigation_id, topic, platforms, status
                FROM investigations
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            ).fetchone()

            posts = connection.execute(
                """
                SELECT platform, external_post_id
                FROM posts
                WHERE investigation_id = ?
                ORDER BY platform
                """,
                (investigation_id,),
            ).fetchall()

            links = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM investigation_posts
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            ).fetchone()["count"]

            investigation_count = connection.execute(
                "SELECT COUNT(*) AS count FROM investigations"
            ).fetchone()["count"]

            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            foreign_key_violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()
        finally:
            connection.close()

        assert investigation_count == 1, investigation_count
        assert json.loads(investigation["platforms"]) == platforms
        assert investigation["status"] == "completed"
        assert len(posts) == 3, len(posts)
        assert {row["platform"] for row in posts} == set(platforms)
        assert links == 3, links
        assert integrity == "ok", integrity
        assert len(foreign_key_violations) == 0, foreign_key_violations

        print("UNIFIED INVESTIGATION INTEGRATION TEST")
        print("-------------------------------------")
        print(f"Investigation ID: {investigation_id}")
        print(f"Platforms: {', '.join(platforms)}")
        print(f"Investigation records: {investigation_count}")
        print(f"Posts saved: {len(posts)}")
        print(f"Investigation-post links: {links}")
        print(f"Final status: {investigation['status']}")
        print(f"SQLite integrity: {integrity}")
        print(f"Foreign key violations: {len(foreign_key_violations)}")
        print("PASS: All three platforms share one investigation.")


if __name__ == "__main__":
    main()
