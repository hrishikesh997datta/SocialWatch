
import argparse
import csv
import hashlib
import json
from itertools import combinations
from pathlib import Path

import cv2
import imagehash
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = BASE_DIR / "exports" / "image_similarity"

# Perceptual hash configuration
PHASH_SIZE = 8
DEFAULT_PHASH_DISTANCE = 8

# ORB configuration
ORB_FEATURES = 1500
RATIO_TEST_THRESHOLD = 0.75
MIN_GOOD_MATCHES = 10
MIN_RANSAC_INLIERS = 12
MIN_INLIER_RATIO = 0.25
# Candidate threshold calibrated on the SocialWatch synthetic image-reuse
# dataset. Revalidate on representative real-world data before production use.
MIN_KEYPOINT_COVERAGE = 0.15
RANSAC_REPROJECTION_THRESHOLD = 5.0


def calculate_sha256(image_path):
    """Calculate SHA-256 of the original image file."""
    sha256 = hashlib.sha256()

    with open(image_path, "rb") as image_file:
        for chunk in iter(lambda: image_file.read(65536), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def load_normalized_image(image_path):
    """Load image and correct its EXIF orientation."""
    with Image.open(image_path) as image:
        image = ImageOps.exif_transpose(image)
        return image.convert("RGB").copy()


def calculate_phash(image):
    """Calculate an 8x8 perceptual hash."""
    return imagehash.phash(image, hash_size=PHASH_SIZE)


def extract_orb_features(image):
    """Extract ORB keypoints and descriptors."""
    image_array = np.asarray(
        image.convert("L"),
        dtype=np.uint8
    )

    orb = cv2.ORB_create(nfeatures=ORB_FEATURES)

    keypoints, descriptors = orb.detectAndCompute(
        image_array,
        None
    )

    return keypoints, descriptors


def compare_orb(image_a, image_b):
    """
    Compare local image features using ORB and RANSAC.

    Returns geometric verification evidence.
    """
    keypoints_a, descriptors_a = extract_orb_features(image_a)
    keypoints_b, descriptors_b = extract_orb_features(image_b)

    result = {
        "keypoints_a": int(len(keypoints_a)),
        "keypoints_b": int(len(keypoints_b)),
        "good_matches": 0,
        "ransac_inliers": 0,
        "inlier_ratio": 0.0,
        "keypoint_coverage": 0.0,
        "geometric_match": False
    }

    if descriptors_a is None or descriptors_b is None:
        return result

    if len(keypoints_a) < 4 or len(keypoints_b) < 4:
        return result

    matcher = cv2.BFMatcher(
        cv2.NORM_HAMMING,
        crossCheck=False
    )

    raw_matches = matcher.knnMatch(
        descriptors_a,
        descriptors_b,
        k=2
    )

    # Lowe ratio test.
    ratio_matches = []

    for pair in raw_matches:
        if len(pair) < 2:
            continue

        first, second = pair

        if first.distance < RATIO_TEST_THRESHOLD * second.distance:
            ratio_matches.append(first)

    # Enforce unique train keypoints.
    # This avoids counting multiple query features against
    # the same target feature.
    ratio_matches.sort(key=lambda match: match.distance)

    good_matches = []
    used_train_indices = set()

    for match in ratio_matches:
        if match.trainIdx in used_train_indices:
            continue

        good_matches.append(match)
        used_train_indices.add(match.trainIdx)

    result["good_matches"] = int(len(good_matches))

    if len(good_matches) < MIN_GOOD_MATCHES:
        return result

    source_points = np.float32([
        keypoints_a[match.queryIdx].pt
        for match in good_matches
    ]).reshape(-1, 1, 2)

    destination_points = np.float32([
        keypoints_b[match.trainIdx].pt
        for match in good_matches
    ]).reshape(-1, 1, 2)

    try:
        cv2.setRNGSeed(42)

        homography, mask = cv2.findHomography(
            source_points,
            destination_points,
            cv2.RANSAC,
            RANSAC_REPROJECTION_THRESHOLD
        )

    except cv2.error:
        homography = None
        mask = None

    if homography is None or mask is None:
        return result

    inliers = int(np.count_nonzero(mask))

    inlier_ratio = (
        inliers / len(good_matches)
        if good_matches else 0.0
    )

    denominator = min(
        len(keypoints_a),
        len(keypoints_b)
    )

    keypoint_coverage = (
        inliers / denominator
        if denominator else 0.0
    )

    geometric_match = (
        inliers >= MIN_RANSAC_INLIERS
        and inlier_ratio >= MIN_INLIER_RATIO
        and keypoint_coverage >= MIN_KEYPOINT_COVERAGE
    )

    result.update({
        "ransac_inliers": int(inliers),
        "inlier_ratio": round(float(inlier_ratio), 4),
        "keypoint_coverage": round(float(keypoint_coverage), 4),
        "geometric_match": bool(geometric_match)
    })

    return result


def load_image_records(manifest_path):
    """Load image records and calculate image fingerprints."""
    manifest_path = Path(manifest_path)

    if not manifest_path.is_absolute():
        manifest_path = BASE_DIR / manifest_path

    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Manifest not found: {manifest_path}"
        )

    records = []
    errors = []

    with open(
        manifest_path,
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        required_columns = {"account_id", "image_path"}

        if not reader.fieldnames or not required_columns.issubset(
            set(reader.fieldnames)
        ):
            raise ValueError(
                "Manifest must contain account_id and image_path."
            )

        for row_number, row in enumerate(reader, start=2):

            account_id = (row.get("account_id") or "").strip()
            image_path_value = (row.get("image_path") or "").strip()

            if not account_id or not image_path_value:
                errors.append({
                    "row": int(row_number),
                    "error": "Missing account_id or image_path"
                })
                continue

            image_path = Path(image_path_value)

            if not image_path.is_absolute():
                image_path = BASE_DIR / image_path

            if not image_path.exists():
                errors.append({
                    "row": int(row_number),
                    "image_path": str(image_path),
                    "error": "Image file not found"
                })
                continue

            try:
                image = load_normalized_image(image_path)

                sha256 = calculate_sha256(image_path)
                phash = calculate_phash(image)

                records.append({
                    "account_id": account_id,
                    "platform": (row.get("platform") or "").strip(),
                    "username": (row.get("username") or "").strip(),
                    "image_type": (row.get("image_type") or "").strip(),
                    "image_path": str(image_path),
                    "sha256": sha256,
                    "phash": str(phash),
                    "image": image
                })

            except (
                OSError,
                UnidentifiedImageError,
                ValueError
            ) as exc:

                errors.append({
                    "row": int(row_number),
                    "image_path": str(image_path),
                    "error": str(exc)
                })

    return records, errors


def compare_image_records(records, phash_threshold=DEFAULT_PHASH_DISTANCE):
    """
    Compare every cross-account image pair.

    Decision precedence:
    1. Exact SHA-256 match
    2. Geometrically verified ORB match
    3. pHash candidate requiring analyst review
    """
    matches = []

    for first, second in combinations(records, 2):

        # Skip comparisons within the same account.
        if first["account_id"] == second["account_id"]:
            continue

        exact_match = (
            first["sha256"] == second["sha256"]
        )

        hash_a = imagehash.hex_to_hash(first["phash"])
        hash_b = imagehash.hex_to_hash(second["phash"])

        phash_distance = int(hash_a - hash_b)

        # ORB is run for every cross-account pair,
        # not just pairs that pass the pHash threshold.
        orb_result = compare_orb(
            first["image"],
            second["image"]
        )

        if exact_match:
            decision = "EXACT_FILE_MATCH"
            match_type = "SHA256"

        elif orb_result["geometric_match"]:
            decision = "VERIFIED_VISUAL_MATCH"
            match_type = "ORB_RANSAC"

        elif phash_distance <= phash_threshold:
            decision = "PHASH_CANDIDATE_REQUIRES_REVIEW"
            match_type = "PHASH"

        else:
            continue

        matches.append({
            "account_a": first["account_id"],
            "account_b": second["account_id"],
            "platform_a": first["platform"],
            "platform_b": second["platform"],
            "username_a": first["username"],
            "username_b": second["username"],
            "image_a": first["image_path"],
            "image_b": second["image_path"],

            "match_type": match_type,
            "decision": decision,

            "exact_sha256_match": bool(exact_match),

            "phash_distance": int(phash_distance),
            "phash_bit_similarity": round(
                1.0 - (phash_distance / 64.0),
                4
            ),

            "orb_keypoints_a": orb_result["keypoints_a"],
            "orb_keypoints_b": orb_result["keypoints_b"],
            "orb_good_matches": orb_result["good_matches"],
            "orb_ransac_inliers": orb_result["ransac_inliers"],
            "orb_inlier_ratio": orb_result["inlier_ratio"],
            "orb_keypoint_coverage": orb_result["keypoint_coverage"],
            "orb_geometric_match": orb_result["geometric_match"]
        })

    return matches


def export_results(
    records,
    matches,
    errors,
    output_dir,
    phash_threshold
):
    """Export analysis results to JSON and CSV."""
    output_dir = Path(output_dir)

    if not output_dir.is_absolute():
        output_dir = BASE_DIR / output_dir

    output_dir.mkdir(parents=True, exist_ok=True)

    results = {
        "module": "SocialWatch Combined Image Similarity",
        "algorithms": [
            "SHA-256",
            "pHash",
            "ORB",
            "RANSAC"
        ],
        "configuration": {
            "phash_size": PHASH_SIZE,
            "phash_threshold": int(phash_threshold),
            "orb_features": ORB_FEATURES,
            "ratio_test_threshold": RATIO_TEST_THRESHOLD,
            "minimum_good_matches": MIN_GOOD_MATCHES,
            "minimum_ransac_inliers": MIN_RANSAC_INLIERS,
            "minimum_inlier_ratio": MIN_INLIER_RATIO,
            "minimum_keypoint_coverage": MIN_KEYPOINT_COVERAGE,
            "ransac_reprojection_threshold": RANSAC_REPROJECTION_THRESHOLD
        },
        "images_processed": int(len(records)),
        "matches_found": int(len(matches)),
        "errors": errors,
        "matches": matches
    }

    json_path = output_dir / "image_similarity_results.json"
    csv_path = output_dir / "image_similarity_matches.csv"

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(
            results,
            file,
            indent=4,
            ensure_ascii=False
        )

    fieldnames = [
        "account_a",
        "account_b",
        "platform_a",
        "platform_b",
        "username_a",
        "username_b",
        "image_a",
        "image_b",
        "match_type",
        "decision",
        "exact_sha256_match",
        "phash_distance",
        "phash_bit_similarity",
        "orb_keypoints_a",
        "orb_keypoints_b",
        "orb_good_matches",
        "orb_ransac_inliers",
        "orb_inlier_ratio",
        "orb_keypoint_coverage",
        "orb_geometric_match"
    ]

    with open(
        csv_path,
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(matches)

    return json_path, csv_path


def run_analysis(
    manifest,
    phash_threshold=DEFAULT_PHASH_DISTANCE,
    output_dir=DEFAULT_OUTPUT_DIR
):
    records, errors = load_image_records(manifest)

    matches = compare_image_records(
        records,
        phash_threshold=phash_threshold
    )

    json_path, csv_path = export_results(
        records,
        matches,
        errors,
        output_dir,
        phash_threshold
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

    print("\n" + "=" * 65)
    print("SOCIALWATCH - COMBINED IMAGE SIMILARITY ANALYSIS")
    print("=" * 65)

    print(f"Images processed: {len(records)}")
    print(f"Cross-account matches: {len(matches)}")

    print(f"\nExact SHA-256 matches: {exact_matches}")
    print(f"ORB + RANSAC matches: {orb_matches}")
    print(f"pHash review candidates: {phash_candidates}")

    print(f"\nImage processing errors: {len(errors)}")

    print("\nExports:")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")

    if errors:
        print("\nProcessing errors:")
        for error in errors:
            print(error)

    print("=" * 65)

    return {
        "images_processed": len(records),
        "matches_found": len(matches),
        "exact_matches": exact_matches,
        "orb_matches": orb_matches,
        "phash_candidates": phash_candidates,
        "errors": len(errors)
    }


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch combined image similarity analysis"
    )

    parser.add_argument(
        "--manifest",
        required=True,
        help="CSV manifest containing account_id and image_path"
    )

    parser.add_argument(
        "--max-distance",
        type=int,
        default=DEFAULT_PHASH_DISTANCE,
        help="Maximum pHash Hamming distance"
    )

    args = parser.parse_args()

    if not 0 <= args.max_distance <= 64:
        parser.error("--max-distance must be between 0 and 64")

    run_analysis(
        manifest=args.manifest,
        phash_threshold=args.max_distance
    )
