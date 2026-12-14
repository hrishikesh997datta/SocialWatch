
"""
SocialWatch - Profile Image Investigation Generator

Creates a dedicated synthetic investigation and links six
profile images to actual SQLite account records.

Existing investigations are preserved.
"""

import csv
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path


# --------------------------------------------------
# PROJECT PATH AND IMPORT CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection, initialize_db


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

IMAGE_DIR = BASE_DIR / "sample_data" / "images"

INVESTIGATION_TOPIC = "SocialWatch Visual Intelligence Test"
TEST_DATE = date(2026, 12, 9)

MANIFEST_PATH = (
    BASE_DIR / "sample_data" / "profile_image_test_manifest.csv"
)

GROUND_TRUTH_PATH = (
    BASE_DIR / "sample_data" / "profile_image_ground_truth.json"
)

PLATFORMS = ["Telegram", "X", "YouTube"]


# --------------------------------------------------
# TEST IMAGE AND ACCOUNT MAPPING
# --------------------------------------------------

IMAGE_DATA = [
    {
        "label": "A",
        "platform": "X",
        "username": "account_A",
        "external_account_id": "SW-VISUAL-A",
        "image": "account_A_original.png",
        "expected_group": "visual_source_1",
    },
    {
        "label": "B",
        "platform": "Telegram",
        "username": "account_B",
        "external_account_id": "SW-VISUAL-B",
        "image": "account_B_exact_copy.png",
        "expected_group": "visual_source_1",
    },
    {
        "label": "C",
        "platform": "YouTube",
        "username": "account_C",
        "external_account_id": "SW-VISUAL-C",
        "image": "account_C_resized.png",
        "expected_group": "visual_source_1",
    },
    {
        "label": "D",
        "platform": "X",
        "username": "account_D",
        "external_account_id": "SW-VISUAL-D",
        "image": "account_D_compressed.jpg",
        "expected_group": "visual_source_1",
    },
    {
        "label": "E",
        "platform": "Telegram",
        "username": "account_E",
        "external_account_id": "SW-VISUAL-E",
        "image": "account_E_modified.png",
        "expected_group": "visual_source_1",
    },
    {
        "label": "F",
        "platform": "YouTube",
        "username": "account_F",
        "external_account_id": "SW-VISUAL-F",
        "image": "account_F_unrelated.png",
        "expected_group": "unrelated_source_1",
    },
]


# --------------------------------------------------
# VALIDATE INPUT IMAGES
# --------------------------------------------------

def validate_images():
    """Check that all required images exist."""

    print("Validating test images...")

    for item in IMAGE_DATA:
        image_path = IMAGE_DIR / item["image"]

        if not image_path.is_file():
            raise FileNotFoundError(
                f"Missing image: {image_path}"
            )

    print(f"Validated {len(IMAGE_DATA)} images.")


# --------------------------------------------------
# CREATE OR REUSE INVESTIGATION
# --------------------------------------------------

def create_investigation(connection):
    """Create or refresh only the dedicated visual test."""

    platforms_json = json.dumps(sorted(PLATFORMS))
    test_date = TEST_DATE.isoformat()

    existing = connection.execute(
        """
        SELECT investigation_id
        FROM investigations
        WHERE topic = ?
          AND start_date = ?
          AND end_date = ?
          AND platforms = ?
        """,
        (
            INVESTIGATION_TOPIC,
            test_date,
            test_date,
            platforms_json,
        ),
    ).fetchone()

    if existing:
        investigation_id = existing["investigation_id"]

        connection.execute(
            """
            DELETE FROM posts
            WHERE investigation_id = ?
            """,
            (investigation_id,),
        )

        connection.execute(
            """
            UPDATE investigations
            SET status = ?
            WHERE investigation_id = ?
            """,
            ("completed", investigation_id),
        )

        print("Existing visual investigation found.")
        print("Refreshing its posts.")

        return investigation_id

    cursor = connection.execute(
        """
        INSERT INTO investigations
        (
            topic,
            start_date,
            end_date,
            platforms,
            status
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            INVESTIGATION_TOPIC,
            test_date,
            test_date,
            platforms_json,
            "completed",
        ),
    )

    return cursor.lastrowid


# --------------------------------------------------
# INSERT OR RETRIEVE SYNTHETIC ACCOUNTS
# --------------------------------------------------

def insert_accounts(connection):
    """Create six accounts and associate profile images."""

    account_ids = {}

    for item in IMAGE_DATA:

        relative_image_path = (
            Path("sample_data")
            / "images"
            / item["image"]
        ).as_posix()

        metadata = {
            "generator": "SocialWatch visual test generator",
            "test_type": "profile_image_similarity",
            "test_account_label": item["label"],
        }

        connection.execute(
            """
            INSERT OR IGNORE INTO accounts
            (
                platform,
                external_account_id,
                username,
                display_name,
                account_created_at,
                profile_image_url,
                followers,
                source_type,
                metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["platform"],
                item["external_account_id"],
                item["username"],
                f"Synthetic Visual Account {item['label']}",
                "2026-01-01",
                relative_image_path,
                100,
                "synthetic",
                json.dumps(metadata),
            ),
        )

        row = connection.execute(
            """
            SELECT account_id
            FROM accounts
            WHERE platform = ?
              AND external_account_id = ?
            """,
            (
                item["platform"],
                item["external_account_id"],
            ),
        ).fetchone()

        if row is None:
            raise RuntimeError(
                f"Unable to retrieve account {item['username']}"
            )

        account_id = row["account_id"]

        # Ensure the dedicated test account has the correct image.
        connection.execute(
            """
            UPDATE accounts
            SET profile_image_url = ?,
                source_type = ?,
                metadata_json = ?
            WHERE account_id = ?
            """,
            (
                relative_image_path,
                "synthetic",
                json.dumps(metadata),
                account_id,
            ),
        )

        account_ids[item["label"]] = account_id

    return account_ids


# --------------------------------------------------
# INSERT SYNTHETIC POSTS
# --------------------------------------------------

def insert_posts(connection, investigation_id, account_ids):
    """Create one post per account for investigation membership."""

    published_at = datetime(
        2026, 12, 9, 12, 0,
        tzinfo=timezone.utc
    ).isoformat()

    post_ids = {}

    for item in IMAGE_DATA:

        label = item["label"]

        metadata = {
            "generator": "SocialWatch visual test generator",
            "test_type": "profile_image_similarity",
            "test_account_label": label,
        }

        cursor = connection.execute(
            """
            INSERT INTO posts
            (
                investigation_id,
                platform,
                external_post_id,
                account_id,
                username,
                text,
                published_at,
                url,
                likes,
                shares,
                views,
                comments,
                media_type,
                media_urls_json,
                language,
                source_type,
                raw_metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                investigation_id,
                item["platform"],
                f"SW-VISUAL-POST-{label}",
                account_ids[label],
                item["username"],
                (
                    "Synthetic visual intelligence test post "
                    f"from {item['username']}."
                ),
                published_at,
                None,
                0,
                0,
                0,
                0,
                "text",
                None,
                "en",
                "synthetic",
                json.dumps(metadata),
            ),
        )

        post_ids[label] = cursor.lastrowid

    return post_ids


# --------------------------------------------------
# EXPORT DATABASE-LINKED MANIFEST
# --------------------------------------------------

def export_manifest(account_ids):
    """Export image records with actual SQLite account IDs."""

    rows = []

    for item in IMAGE_DATA:

        rows.append({
            "db_account_id": account_ids[item["label"]],
            "external_account_id": item["external_account_id"],
            "platform": item["platform"],
            "username": item["username"],
            "profile_image_path": (
                Path("sample_data")
                / "images"
                / item["image"]
            ).as_posix(),
            "expected_visual_group": item["expected_group"],
            "source_type": "synthetic",
        })

    with MANIFEST_PATH.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(rows[0].keys()),
        )

        writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------
# EXPORT GROUND TRUTH
# --------------------------------------------------

def export_ground_truth(
    investigation_id,
    account_ids,
    post_ids,
):
    """Export expected relationships separately from detection."""

    ground_truth = {
        "investigation_id": investigation_id,
        "dataset_type": "synthetic",
        "test_type": "profile_image_similarity",
        "description": (
            "Accounts A-E use transformations of one source image. "
            "Account F uses an unrelated image."
        ),
        "accounts": [],
        "expected_related_accounts": ["A", "B", "C", "D", "E"],
        "expected_unrelated_accounts": ["F"],
    }

    for item in IMAGE_DATA:

        label = item["label"]

        ground_truth["accounts"].append({
            "label": label,
            "account_id": account_ids[label],
            "post_id": post_ids[label],
            "expected_visual_group": item["expected_group"],
            "profile_image": (
                Path("sample_data")
                / "images"
                / item["image"]
            ).as_posix(),
        })

    GROUND_TRUTH_PATH.write_text(
        json.dumps(ground_truth, indent=4),
        encoding="utf-8",
    )


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("\nSOCIALWATCH PROFILE IMAGE TEST GENERATOR")
    print("----------------------------------------")

    validate_images()

    initialize_db()

    # The connection context commits on successful exit
    # and rolls back if a database operation raises an error.
    with get_connection() as connection:

        investigation_id = create_investigation(connection)

        account_ids = insert_accounts(connection)

        post_ids = insert_posts(
            connection,
            investigation_id,
            account_ids,
        )

    # Export files only after successful database insertion.
    export_manifest(account_ids)

    export_ground_truth(
        investigation_id,
        account_ids,
        post_ids,
    )

    print("\nINVESTIGATION CREATED SUCCESSFULLY")
    print("----------------------------------")
    print("Investigation ID:", investigation_id)
    print("Topic:", INVESTIGATION_TOPIC)
    print("Accounts:", len(account_ids))
    print("Posts:", len(post_ids))
    print("Images linked:", len(IMAGE_DATA))

    print("\nACCOUNT MAPPING")

    for label, account_id in account_ids.items():
        print(
            f"Account {label}: SQLite ID = {account_id}"
        )

    print("\nManifest:", MANIFEST_PATH)
    print("Ground truth:", GROUND_TRUTH_PATH)

    print("\nExisting investigations were not modified.")


if __name__ == "__main__":
    main()
