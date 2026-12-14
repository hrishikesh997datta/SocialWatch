
"""
SocialWatch - Database-Driven Profile Image Analysis

Reads profile images directly from SQLite and reuses the
existing SHA-256, pHash, ORB and RANSAC detection engine.

Does not modify the existing image_similarity.py module.
"""

import argparse
import json
from pathlib import Path

from PIL import UnidentifiedImageError

from database.db import get_connection
from processing.image_similarity import (
    BASE_DIR,
    DEFAULT_PHASH_DISTANCE,
    compare_image_records,
    calculate_phash,
    calculate_sha256,
    export_results,
    load_normalized_image,
)


DEFAULT_OUTPUT_DIR = BASE_DIR / "exports" / "image_similarity"


def load_profile_images_from_database(investigation_id):
    """
    Fetch profile images for accounts associated with an investigation.

    Only accounts linked to posts in the selected investigation
    are included.
    """

    records = []
    errors = []

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT
                a.account_id,
                a.platform,
                a.username,
                a.profile_image_url,
                a.source_type
            FROM accounts AS a
            INNER JOIN posts AS p
                ON p.account_id = a.account_id
            WHERE p.investigation_id = ?
              AND a.profile_image_url IS NOT NULL
              AND TRIM(a.profile_image_url) != ''
            ORDER BY a.account_id
            """,
            (investigation_id,),
        ).fetchall()

    if not rows:
        raise ValueError(
            f"No profile images found for investigation "
            f"{investigation_id}."
        )

    for row in rows:

        account_id = int(row["account_id"])
        image_path_value = row["profile_image_url"]

        image_path = Path(image_path_value)

        # Resolve project-relative paths.
        if not image_path.is_absolute():
            image_path = BASE_DIR / image_path

        if not image_path.is_file():
            errors.append({
                "account_id": account_id,
                "username": row["username"],
                "image_path": str(image_path),
                "error": "Profile image file not found",
            })
            continue

        try:
            image = load_normalized_image(image_path)

            sha256 = calculate_sha256(image_path)
            phash = calculate_phash(image)

            records.append({
                "account_id": account_id,
                "platform": row["platform"],
                "username": row["username"],
                "image_type": "profile",
                "image_path": str(image_path),
                "source_type": row["source_type"],
                "sha256": sha256,
                "phash": str(phash),
                "image": image,
            })

        except (
            OSError,
            UnidentifiedImageError,
            ValueError,
        ) as exc:

            errors.append({
                "account_id": account_id,
                "username": row["username"],
                "image_path": str(image_path),
                "error": str(exc),
            })

    return records, errors


def run_profile_image_analysis(
    investigation_id,
    phash_threshold=DEFAULT_PHASH_DISTANCE,
    output_dir=None,
):
    """Run database-driven profile image similarity analysis."""

    print("\n" + "=" * 65)
    print("SOCIALWATCH - DATABASE PROFILE IMAGE ANALYSIS")
    print("=" * 65)

    print("Investigation ID:", investigation_id)

    records, errors = load_profile_images_from_database(
        investigation_id
    )

    if len(records) < 2:
        raise ValueError(
            "At least two valid profile images are required "
            "for cross-account comparison."
        )

    print("Profile images loaded:", len(records))
    print("Image loading errors:", len(errors))

    print("\nRunning SHA-256, pHash, ORB and RANSAC comparisons...")

    matches = compare_image_records(
        records,
        phash_threshold=phash_threshold,
    )

    if output_dir is None:
        output_dir = (
            DEFAULT_OUTPUT_DIR
            / f"investigation_{investigation_id}"
        )

    json_path, csv_path = export_results(
        records=records,
        matches=matches,
        errors=errors,
        output_dir=output_dir,
        phash_threshold=phash_threshold,
    )

    # Add investigation and data-source information to JSON.
    with json_path.open("r", encoding="utf-8") as file:
        results = json.load(file)

    results["investigation_id"] = int(investigation_id)
    results["data_source"] = "SQLite"
    results["image_type"] = "profile"
    results["dataset_source_types"] = sorted({
        record["source_type"]
        for record in records
    })

    results["accounts_analyzed"] = [
        {
            "account_id": record["account_id"],
            "platform": record["platform"],
            "username": record["username"],
            "image_path": record["image_path"],
            "source_type": record["source_type"],
        }
        for record in records
    ]

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            results,
            file,
            indent=4,
            ensure_ascii=False,
        )

    exact_matches = sum(
        1 for match in matches
        if match["decision"] == "EXACT_FILE_MATCH"
    )

    orb_matches = sum(
        1 for match in matches
        if match["decision"] == "VERIFIED_VISUAL_MATCH"
    )

    phash_candidates = sum(
        1 for match in matches
        if match["decision"] == "PHASH_CANDIDATE_REQUIRES_REVIEW"
    )

    print("\n" + "-" * 65)
    print("ANALYSIS SUMMARY")
    print("-" * 65)

    print("Investigation ID:", investigation_id)
    print("Images processed:", len(records))
    print("Cross-account matches:", len(matches))

    print("\nExact SHA-256 matches:", exact_matches)
    print("ORB + RANSAC matches:", orb_matches)
    print("pHash review candidates:", phash_candidates)

    print("\nImage processing errors:", len(errors))

    print("\nExported files:")
    print("JSON:", json_path)
    print("CSV:", csv_path)

    if errors:
        print("\nProcessing errors:")

        for error in errors:
            print(error)

    print("=" * 65)

    return {
        "investigation_id": investigation_id,
        "images_processed": len(records),
        "matches_found": len(matches),
        "exact_matches": exact_matches,
        "orb_matches": orb_matches,
        "phash_candidates": phash_candidates,
        "errors": len(errors),
        "json_path": str(json_path),
        "csv_path": str(csv_path),
    }


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description=(
            "Database-driven SocialWatch profile image analysis"
        )
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        required=True,
        help="SQLite investigation ID",
    )

    parser.add_argument(
        "--max-distance",
        type=int,
        default=DEFAULT_PHASH_DISTANCE,
        help="Maximum pHash Hamming distance",
    )

    args = parser.parse_args()

    if not 0 <= args.max_distance <= 64:
        parser.error(
            "--max-distance must be between 0 and 64"
        )

    run_profile_image_analysis(
        investigation_id=args.investigation_id,
        phash_threshold=args.max_distance,
    )
