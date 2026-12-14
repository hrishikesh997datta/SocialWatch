
"""
SocialWatch - Platform Naming Migration

1. Creates a SQLite backup.
2. Checks for account uniqueness conflicts.
3. Normalises platform names.
4. Normalises investigation platform lists.
5. Verifies record counts and foreign keys.

Existing records are preserved.
"""

import sys
import json
import sqlite3

from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import DB_PATH, get_connection


ALLOWED_PLATFORMS = {"telegram", "x", "youtube"}


def get_counts(connection):

    return {
        "investigations": connection.execute(
            "SELECT COUNT(*) FROM investigations"
        ).fetchone()[0],

        "accounts": connection.execute(
            "SELECT COUNT(*) FROM accounts"
        ).fetchone()[0],

        "posts": connection.execute(
            "SELECT COUNT(*) FROM posts"
        ).fetchone()[0]
    }


def create_backup():

    backup_dir = BASE_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_path = backup_dir / (
        f"socialwatch_before_platform_migration_{timestamp}.db"
    )

    source = sqlite3.connect(DB_PATH)
    destination = sqlite3.connect(backup_path)

    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    print("Database backup created:")
    print(backup_path)

    return backup_path


def migrate():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DB_PATH}"
        )

    # Create backup before any changes.
    backup_path = create_backup()

    connection = get_connection()

    try:
        before = get_counts(connection)

        print("\nRecords before migration:")
        print(before)

        connection.execute("BEGIN IMMEDIATE")

        # Check account uniqueness before normalisation.
        conflicts = connection.execute(
            """
            SELECT
                LOWER(TRIM(platform)),
                external_account_id,
                COUNT(*)
            FROM accounts
            GROUP BY
                LOWER(TRIM(platform)),
                external_account_id
            HAVING COUNT(*) > 1
            """
        ).fetchall()

        if conflicts:
            raise RuntimeError(
                "Account uniqueness conflicts detected. "
                "Migration cancelled."
            )

        # Check platform values in accounts and posts.
        for table in ("accounts", "posts"):

            rows = connection.execute(
                f"SELECT DISTINCT platform FROM {table}"
            ).fetchall()

            for row in rows:

                normalised = (
                    row["platform"].strip().lower()
                )

                if normalised not in ALLOWED_PLATFORMS:
                    raise RuntimeError(
                        f"Unknown platform in {table}: "
                        f"{row['platform']}"
                    )

        # 1. Standardise account platform names.
        connection.execute(
            """
            UPDATE accounts
            SET platform = LOWER(TRIM(platform))
            """
        )

        # 2. Standardise post platform names.
        connection.execute(
            """
            UPDATE posts
            SET platform = LOWER(TRIM(platform))
            """
        )

        # 3. Standardise investigation platform arrays.
        investigations = connection.execute(
            """
            SELECT investigation_id, platforms
            FROM investigations
            """
        ).fetchall()

        for investigation in investigations:

            try:
                platforms = json.loads(
                    investigation["platforms"]
                )
            except (TypeError, json.JSONDecodeError):
                raise RuntimeError(
                    "Invalid platform JSON in investigation "
                    f"{investigation['investigation_id']}"
                )

            if not isinstance(platforms, list):
                raise RuntimeError(
                    "Investigation platforms must be a list. "
                    f"Investigation ID: "
                    f"{investigation['investigation_id']}"
                )

            normalised_platforms = []

            for platform in platforms:

                if not isinstance(platform, str):
                    raise RuntimeError(
                        "Invalid platform value in investigation "
                        f"{investigation['investigation_id']}"
                    )

                normalised = platform.strip().lower()

                if normalised not in ALLOWED_PLATFORMS:
                    raise RuntimeError(
                        f"Unknown investigation platform: {platform}"
                    )

                if normalised not in normalised_platforms:
                    normalised_platforms.append(normalised)

            connection.execute(
                """
                UPDATE investigations
                SET platforms = ?
                WHERE investigation_id = ?
                """,
                (
                    json.dumps(normalised_platforms),
                    investigation["investigation_id"]
                )
            )

        # Verify record counts.
        after = get_counts(connection)

        if before != after:
            raise RuntimeError(
                "Record count changed unexpectedly. "
                "Migration cancelled."
            )

        # Verify foreign-key integrity.
        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise RuntimeError(
                "Foreign-key violations detected. "
                "Migration cancelled."
            )

        # Verify all stored platform names are standardised.
        for table in ("accounts", "posts"):

            rows = connection.execute(
                f"SELECT DISTINCT platform FROM {table}"
            ).fetchall()

            for row in rows:

                if row["platform"] not in ALLOWED_PLATFORMS:
                    raise RuntimeError(
                        f"Platform normalisation failed in {table}."
                    )

        connection.commit()

        print("\n===== MIGRATION SUCCESSFUL =====")
        print("Platform names standardised.")
        print("Investigation platform lists updated.")
        print("Record counts preserved.")
        print("Foreign-key integrity verified.")

        print("\nRecords after migration:")
        print(after)

        print("\nBackup retained at:")
        print(backup_path)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":

    try:
        migrate()

    except Exception as error:
        print("\nMIGRATION FAILED:")
        print(type(error).__name__, str(error))
        print("Database transaction rolled back.")
