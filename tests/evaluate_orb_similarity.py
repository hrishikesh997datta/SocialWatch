
from pathlib import Path

import cv2
import numpy as np


BASE_DIR = Path(__file__).resolve().parent.parent
IMAGE_DIR = BASE_DIR / "sample_data" / "images"

ORB_FEATURES = 1500
RATIO_TEST_THRESHOLD = 0.75

MIN_GOOD_MATCHES = 10
MIN_RANSAC_INLIERS = 12
MIN_INLIER_RATIO = 0.25

RANSAC_REPROJECTION_THRESHOLD = 5.0


def load_grayscale(image_path):
    image = cv2.imread(
        str(image_path),
        cv2.IMREAD_GRAYSCALE
    )

    if image is None:
        raise ValueError(
            f"Unable to read image: {image_path}"
        )

    return image


def extract_orb_features(image):
    orb = cv2.ORB_create(
        nfeatures=ORB_FEATURES
    )

    keypoints, descriptors = orb.detectAndCompute(
        image,
        None
    )

    return keypoints, descriptors


def compare_orb(image_a_path, image_b_path):

    image_a = load_grayscale(image_a_path)
    image_b = load_grayscale(image_b_path)

    keypoints_a, descriptors_a = extract_orb_features(image_a)
    keypoints_b, descriptors_b = extract_orb_features(image_b)

    result = {
        "keypoints_a": int(len(keypoints_a)),
        "keypoints_b": int(len(keypoints_b)),
        "good_matches": 0,
        "ransac_inliers": 0,
        "inlier_ratio": 0.0,
        "match_ratio": 0.0,
        "result": "INSUFFICIENT_FEATURES"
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

    good_matches = []

    for pair in raw_matches:

        if len(pair) < 2:
            continue

        first, second = pair

        if first.distance < RATIO_TEST_THRESHOLD * second.distance:
            good_matches.append(first)

    result["good_matches"] = int(len(good_matches))

    if len(good_matches) < MIN_GOOD_MATCHES:
        result["result"] = "INSUFFICIENT_MATCH_EVIDENCE"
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
        result["result"] = "GEOMETRIC_VERIFICATION_FAILED"
        return result

    inliers = int(np.count_nonzero(mask))

    inlier_ratio = (
        inliers / len(good_matches)
        if good_matches
        else 0.0
    )

    denominator = min(
        len(keypoints_a),
        len(keypoints_b)
    )

    match_ratio = (
        inliers / denominator
        if denominator > 0
        else 0.0
    )

    result["ransac_inliers"] = inliers
    result["inlier_ratio"] = round(float(inlier_ratio), 4)
    result["match_ratio"] = round(float(match_ratio), 4)

    if (
        inliers >= MIN_RANSAC_INLIERS
        and inlier_ratio >= MIN_INLIER_RATIO
    ):
        result["result"] = "POTENTIAL_VISUAL_MATCH"
    else:
        result["result"] = "INSUFFICIENT_GEOMETRIC_EVIDENCE"

    return result


def main():

    original = IMAGE_DIR / "account_A_original.png"

    test_images = [
        "account_B_exact_copy.png",
        "account_C_resized.png",
        "account_D_compressed.jpg",
        "account_E_modified.png",
        "evaluation_horizontal_flip.png",
        "evaluation_cropped.png",
        "evaluation_rotated_15_degrees.png",
        "evaluation_colour_adjusted.png",
        "evaluation_text_overlay.png",
        "account_F_unrelated.png"
    ]

    print("=" * 75)
    print("SOCIALWATCH - ORB + RANSAC IMAGE EVALUATION")
    print("=" * 75)

    print(f"Minimum good matches: {MIN_GOOD_MATCHES}")
    print(f"Minimum RANSAC inliers: {MIN_RANSAC_INLIERS}")
    print(f"Minimum inlier ratio: {MIN_INLIER_RATIO}")

    for filename in test_images:

        image_path = IMAGE_DIR / filename

        if not image_path.exists():
            print(f"\n{filename}: TEST IMAGE NOT FOUND")
            continue

        result = compare_orb(
            original,
            image_path
        )

        print(f"\nImage: {filename}")
        print(f"Good matches: {result['good_matches']}")
        print(f"RANSAC inliers: {result['ransac_inliers']}")
        print(f"Inlier ratio: {result['inlier_ratio']}")
        print(f"Match ratio: {result['match_ratio']}")
        print(f"Result: {result['result']}")

    print("\n" + "=" * 75)
    print("ORB + RANSAC EVALUATION COMPLETED")
    print("=" * 75)


if __name__ == "__main__":
    main()
