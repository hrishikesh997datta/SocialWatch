"""
SocialWatch Image Similarity Evaluator

Evaluates image_similarity_results.json against the controlled synthetic
ground_truth.json dataset. It evaluates cross-account pairs only, matching
files by basename so Windows absolute paths can be compared with relative
ground-truth paths.

Run from the SocialWatch project root:
    python -m processing.evaluate_image_similarity

Optional:
    python -m processing.evaluate_image_similarity ^
        --ground-truth sample_data\\image_reuse_test\\ground_truth.json ^
        --results exports\\image_similarity\\image_similarity_results.json
"""

import argparse
import csv
import itertools
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_GROUND_TRUTH = (
    BASE_DIR / "sample_data" / "image_reuse_test" / "ground_truth.json"
)
DEFAULT_RESULTS = (
    BASE_DIR / "exports" / "image_similarity" / "image_similarity_results.json"
)
DEFAULT_OUTPUT_DIR = BASE_DIR / "exports" / "image_similarity"

CONFIRMED_DECISIONS = {
    "EXACT_FILE_MATCH",
    "VERIFIED_VISUAL_MATCH",
}
REVIEW_DECISION = "PHASH_CANDIDATE_REQUIRES_REVIEW"


def normalise_image_id(path_value):
    """Return a platform-independent image identifier."""
    return str(path_value).strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()


def pair_key(image_a, image_b):
    """Create an order-independent key for an image pair."""
    return tuple(sorted((normalise_image_id(image_a), normalise_image_id(image_b))))


def load_json(path, label):
    path = Path(path)
    if not path.is_absolute():
        path = BASE_DIR / path
    if not path.exists():
        raise FileNotFoundError(f"{label} file not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def build_ground_truth_pairs(ground_truth):
    """
    Build every cross-account pair from the image inventory.

    Two images are positive when they share source_image_id. Same-account
    pairs are excluded because the detection engine skips those comparisons.
    """
    images = ground_truth.get("images", [])
    if not images:
        raise ValueError("ground_truth.json does not contain an images list.")

    seen_ids = {}
    for image in images:
        image_id = normalise_image_id(image["image_path"])
        if image_id in seen_ids:
            raise ValueError(
                "Image basename collision in ground truth: "
                f"{image_id!r}. Use unique image filenames or path-relative IDs."
            )
        seen_ids[image_id] = image

    pairs = {}
    for first, second in itertools.combinations(images, 2):
        if first["account_id"] == second["account_id"]:
            continue

        key = pair_key(first["image_path"], second["image_path"])
        pairs[key] = {
            "image_a": first["image_path"],
            "image_b": second["image_path"],
            "account_a": first["account_id"],
            "account_b": second["account_id"],
            "source_image_a": first["source_image_id"],
            "source_image_b": second["source_image_id"],
            "actual_positive": (
                first["source_image_id"] == second["source_image_id"]
            ),
            "variant_a": first.get("variant", ""),
            "variant_b": second.get("variant", ""),
        }

    declared_positive_count = len(ground_truth.get("expected_positive_pairs", []))
    calculated_positive_count = sum(
        1 for pair in pairs.values() if pair["actual_positive"]
    )
    if declared_positive_count and declared_positive_count != calculated_positive_count:
        raise ValueError(
            "Ground-truth consistency check failed: "
            f"expected_positive_pairs lists {declared_positive_count}, "
            f"but image lineage produces {calculated_positive_count} "
            "cross-account positive pairs."
        )

    return pairs


def index_detections(results):
    detections = {}
    for match in results.get("matches", []):
        key = pair_key(match["image_a"], match["image_b"])
        if key in detections:
            raise ValueError(
                "Duplicate detection pair in results: "
                f"{key[0]} <-> {key[1]}"
            )
        detections[key] = match

    unknown = set(detections)
    return detections, unknown


def calculate_metrics(actual_by_pair, predicted_pairs):
    tp = fp = fn = tn = 0

    for key, actual_positive in actual_by_pair.items():
        predicted_positive = key in predicted_pairs

        if actual_positive and predicted_positive:
            tp += 1
        elif not actual_positive and predicted_positive:
            fp += 1
        elif actual_positive and not predicted_positive:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    accuracy = (
        (tp + tn) / (tp + fp + fn + tn)
        if (tp + fp + fn + tn)
        else 0.0
    )

    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "accuracy": round(accuracy, 4),
        "evaluated_pairs": tp + fp + fn + tn,
    }


def evaluate(ground_truth, results):
    ground_pairs = build_ground_truth_pairs(ground_truth)
    detections, _ = index_detections(results)

    actual_by_pair = {
        key: pair["actual_positive"] for key, pair in ground_pairs.items()
    }

    confirmed_pairs = {
        key for key, match in detections.items()
        if match.get("decision") in CONFIRMED_DECISIONS
    }
    candidate_inclusive_pairs = {
        key for key, match in detections.items()
        if match.get("decision") in CONFIRMED_DECISIONS
        or match.get("decision") == REVIEW_DECISION
    }

    confirmed_metrics = calculate_metrics(actual_by_pair, confirmed_pairs)
    inclusive_metrics = calculate_metrics(
        actual_by_pair, candidate_inclusive_pairs
    )

    rows = []
    for key, truth in ground_pairs.items():
        match = detections.get(key, {})
        decision = match.get("decision", "NO_DETECTION")
        rows.append({
            **truth,
            "decision": decision,
            "match_type": match.get("match_type", ""),
            "phash_distance": match.get("phash_distance", ""),
            "orb_ransac_inliers": match.get("orb_ransac_inliers", ""),
            "orb_inlier_ratio": match.get("orb_inlier_ratio", ""),
            "orb_keypoint_coverage": match.get("orb_keypoint_coverage", ""),
            "confirmed_prediction": key in confirmed_pairs,
            "candidate_inclusive_prediction": key in candidate_inclusive_pairs,
            "confirmed_outcome": (
                "TP" if truth["actual_positive"] and key in confirmed_pairs
                else "FP" if not truth["actual_positive"] and key in confirmed_pairs
                else "FN" if truth["actual_positive"]
                else "TN"
            ),
        })

    decision_counts = {}
    for match in detections.values():
        decision = match.get("decision", "UNKNOWN")
        decision_counts[decision] = decision_counts.get(decision, 0) + 1

    unknown_detection_pairs = sorted(set(detections) - set(ground_pairs))

    report = {
        "module": "SocialWatch Image Similarity Evaluation",
        "dataset": ground_truth.get("dataset"),
        "synthetic_only": ground_truth.get("synthetic_only", False),
        "images_in_ground_truth": len(ground_truth.get("images", [])),
        "cross_account_pairs_evaluated": len(ground_pairs),
        "ground_truth_positive_pairs": sum(actual_by_pair.values()),
        "ground_truth_negative_pairs": (
            len(actual_by_pair) - sum(actual_by_pair.values())
        ),
        "images_processed_by_engine": results.get("images_processed"),
        "engine_reported_matches": results.get("matches_found"),
        "engine_errors": results.get("errors", []),
        "detection_counts_by_decision": decision_counts,
        "confirmed_detection_metrics": confirmed_metrics,
        "candidate_inclusive_metrics": inclusive_metrics,
        "unmatched_result_pairs": [
            list(pair) for pair in unknown_detection_pairs
        ],
        "interpretation": {
            "confirmed": (
                "Only EXACT_FILE_MATCH and VERIFIED_VISUAL_MATCH count "
                "as positive detections."
            ),
            "candidate_inclusive": (
                "PHASH_CANDIDATE_REQUIRES_REVIEW is also counted as a positive "
                "prediction to measure the review queue's precision/recall."
            ),
            "scope": (
                "These metrics apply only to this controlled synthetic dataset; "
                "they do not establish real-world performance or coordination."
            ),
        },
    }

    return report, rows


def export_report(report, rows, output_dir):
    output_dir = Path(output_dir)
    if not output_dir.is_absolute():
        output_dir = BASE_DIR / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "image_similarity_evaluation.json"
    csv_path = output_dir / "image_similarity_pair_evaluation.csv"

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4, ensure_ascii=False)

    fieldnames = [
        "image_a", "image_b", "account_a", "account_b",
        "source_image_a", "source_image_b", "variant_a", "variant_b",
        "actual_positive", "decision", "match_type", "phash_distance",
        "orb_ransac_inliers", "orb_inlier_ratio", "orb_keypoint_coverage",
        "confirmed_prediction", "candidate_inclusive_prediction",
        "confirmed_outcome",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return json_path, csv_path


def print_metrics(title, metrics):
    print(f"\n{title}")
    print("-" * len(title))
    print(
        "TP: {true_positive} | FP: {false_positive} | "
        "FN: {false_negative} | TN: {true_negative}".format(**metrics)
    )
    print(
        "Precision: {precision:.2%} | Recall: {recall:.2%} | "
        "F1: {f1_score:.2%} | Accuracy: {accuracy:.2%}".format(**metrics)
    )


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate SocialWatch image similarity detections."
    )
    parser.add_argument(
        "--ground-truth",
        default=str(DEFAULT_GROUND_TRUTH),
        help="Path to ground_truth.json",
    )
    parser.add_argument(
        "--results",
        default=str(DEFAULT_RESULTS),
        help="Path to image_similarity_results.json",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory for evaluation JSON and CSV exports",
    )
    args = parser.parse_args()

    ground_truth = load_json(args.ground_truth, "Ground truth")
    results = load_json(args.results, "Image similarity results")

    report, rows = evaluate(ground_truth, results)
    json_path, csv_path = export_report(report, rows, args.output_dir)

    print("\n" + "=" * 68)
    print("SOCIALWATCH - IMAGE SIMILARITY EVALUATION")
    print("=" * 68)
    print(f"Images in ground truth: {report['images_in_ground_truth']}")
    print(f"Cross-account pairs evaluated: {report['cross_account_pairs_evaluated']}")
    print(f"Ground-truth positive pairs: {report['ground_truth_positive_pairs']}")
    print(f"Ground-truth negative pairs: {report['ground_truth_negative_pairs']}")
    print(f"Engine detections: {report['engine_reported_matches']}")
    print(f"Detection breakdown: {report['detection_counts_by_decision']}")

    print_metrics(
        "A. CONFIRMED MATCHES (SHA-256 + ORB/RANSAC)",
        report["confirmed_detection_metrics"],
    )
    print_metrics(
        "B. ALL CANDIDATES (INCLUDING pHASH REVIEW QUEUE)",
        report["candidate_inclusive_metrics"],
    )

    print("\nExports:")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    print("\nNote: This is synthetic-dataset validation, not real-world validation.")
    print("=" * 68)


if __name__ == "__main__":
    main()
