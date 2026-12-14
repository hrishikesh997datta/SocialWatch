
"""
SocialWatch - Platform Naming Audit

Read-only audit. Does not modify the database.
"""

import sys
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection


def main():

    connection = get_connection()

    try:
        print("\n===== ACCOUNT PLATFORM AUDIT =====")

        rows = connection.execute(
            """
            SELECT platform, COUNT(*) AS total
            FROM accounts
            GROUP BY platform
            ORDER BY platform
            """
        ).fetchall()

        for row in rows:
            print(dict(row))

        print("\n===== POST PLATFORM AUDIT =====")

        rows = connection.execute(
            """
            SELECT platform, COUNT(*) AS total
            FROM posts
            GROUP BY platform
            ORDER BY platform
            """
        ).fetchall()

        for row in rows:
            print(dict(row))

        print("\n===== INVESTIGATION PLATFORM AUDIT =====")

        rows = connection.execute(
            """
            SELECT investigation_id, topic, platforms
            FROM investigations
            ORDER BY investigation_id
            """
        ).fetchall()

        for row in rows:
            try:
                platforms = json.loads(row["platforms"])
            except (TypeError, json.JSONDecodeError):
                platforms = "INVALID JSON"

            print({
                "investigation_id": row["investigation_id"],
                "topic": row["topic"],
                "platforms": platforms
            })

        print("\n===== FOREIGN KEY INTEGRITY =====")

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            for violation in violations:
                print(dict(violation))
        else:
            print("No foreign key violations found.")

        print("\nPlatform audit completed.")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
