
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection

def main():

    connection = get_connection()

    try:
        print("\n===== DUPLICATE POSTS WITHIN INVESTIGATIONS =====")

        duplicates = connection.execute(
            """
            SELECT
                investigation_id,
                platform,
                external_post_id,
                COUNT(*) AS duplicate_count
            FROM posts
            WHERE external_post_id IS NOT NULL
            GROUP BY
                investigation_id,
                platform,
                external_post_id
            HAVING COUNT(*) > 1
            ORDER BY duplicate_count DESC
            """
        ).fetchall()

        if duplicates:
            print("Duplicates found:")

            for row in duplicates:
                print(dict(row))
        else:
            print("No duplicate posts within investigations.")

        print("\n===== MISSING REQUIRED POST FIELDS =====")

        missing = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM posts
            WHERE external_post_id IS NULL
               OR TRIM(external_post_id) = ''
               OR text IS NULL
               OR TRIM(text) = ''
               OR published_at IS NULL
               OR TRIM(published_at) = ''
               OR platform IS NULL
               OR TRIM(platform) = ''
            """
        ).fetchone()

        print("Posts with missing required fields:", missing["total"])

        print("\n===== ACCOUNT VALIDATION =====")

        invalid_accounts = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM accounts
            WHERE external_account_id IS NULL
               OR TRIM(external_account_id) = ''
               OR platform NOT IN ('telegram', 'x', 'youtube')
            """
        ).fetchone()

        print(
            "Accounts with invalid required fields:",
            invalid_accounts["total"]
        )

        print("\nDuplicate and validation audit completed.")

    finally:
        connection.close()

if __name__ == "__main__":
    main()