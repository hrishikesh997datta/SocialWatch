
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection


def main():

    connection = get_connection()

    try:
        print("\n===== ACCOUNT NORMALISATION CONFLICT CHECK =====")

        conflicts = connection.execute(
            """
            SELECT
                LOWER(TRIM(platform)) AS normalised_platform,
                external_account_id,
                COUNT(*) AS total,
                GROUP_CONCAT(account_id) AS account_ids,
                GROUP_CONCAT(platform) AS current_platforms
            FROM accounts
            GROUP BY LOWER(TRIM(platform)), external_account_id
            HAVING COUNT(*) > 1
            """
        ).fetchall()

        if conflicts:
            print("Potential conflicts found:")

            for row in conflicts:
                print(dict(row))
        else:
            print("No account uniqueness conflicts found.")

        print("\n===== UNKNOWN PLATFORM VALUES =====")

        allowed = ("telegram", "x", "youtube")

        placeholders = ",".join("?" for _ in allowed)

        for table in ("accounts", "posts"):

            rows = connection.execute(
                f"""
                SELECT DISTINCT platform
                FROM {table}
                WHERE LOWER(TRIM(platform)) NOT IN ({placeholders})
                """,
                allowed
            ).fetchall()

            print(f"{table}:")

            if rows:
                for row in rows:
                    print(dict(row))
            else:
                print("No unknown platform values.")

        print("\nConflict check completed.")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
