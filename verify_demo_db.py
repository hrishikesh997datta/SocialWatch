
import argparse
import sqlite3
from pathlib import Path

DB_PATH = Path("demo_runtime/socialwatch_demo.db")


def main():
    parser = argparse.ArgumentParser(
        description="Verify SocialWatch demo database."
    )
    parser.add_argument(
        "--investigation-id",
        type=int,
        help="Investigation ID to verify. Defaults to the latest investigation."
    )
    args = parser.parse_args()

    print("Database exists:", DB_PATH.exists())

    if not DB_PATH.exists():
        print("ERROR: Demo database not found.")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        if args.investigation_id is not None:
            investigation = conn.execute(
                """
                SELECT investigation_id, topic, status
                FROM investigations
                WHERE investigation_id = ?
                """,
                (args.investigation_id,)
            ).fetchone()
        else:
            investigation = conn.execute(
                """
                SELECT investigation_id, topic, status
                FROM investigations
                ORDER BY investigation_id DESC
                LIMIT 1
                """
            ).fetchone()

        if investigation is None:
            print("No matching investigation found.")
            return

        investigation_id, topic, status = investigation

        post_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM investigation_posts
            WHERE investigation_id = ?
            """,
            (investigation_id,)
        ).fetchone()[0]

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        print("\n========== DATABASE VERIFICATION ==========")
        print("Investigation ID:", investigation_id)
        print("Topic:", topic)
        print("Status:", status)
        print("Posts linked:", post_count)
        print("Database integrity:", integrity)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
