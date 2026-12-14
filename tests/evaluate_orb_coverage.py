
import json
import os

RESULTS = "exports/image_similarity/image_similarity_results.json"
GROUND_TRUTH = "sample_data/image_reuse_test/ground_truth.json"

with open(RESULTS, encoding="utf-8") as f:
    results = json.load(f)

with open(GROUND_TRUTH, encoding="utf-8") as f:
    ground_truth = json.load(f)


def pair(a, b):
    return tuple(sorted((
        os.path.basename(a).casefold(),
        os.path.basename(b).casefold()
    )))


positive = {
    pair(x["image_a"], x["image_b"])
    for x in ground_truth["expected_positive_pairs"]
}

total_pairs = (
    ground_truth["summary"]["expected_positive_pairs"]
    + ground_truth["summary"]["expected_negative_pairs"]
)

exact_matches = set()
orb_matches = []

for item in results["matches"]:
    p = pair(item["image_a"], item["image_b"])

    if item.get("match_type") == "SHA256":
        exact_matches.add(p)

    elif item.get("match_type") == "ORB_RANSAC":
        orb_matches.append((p, item.get("orb_keypoint_coverage", 0)))


print("EXACT SHA MATCHES:", len(exact_matches))
print("ORB MATCHES:", len(orb_matches))
print("\nCOVERAGE THRESHOLD EVALUATION")
print("-" * 90)

for threshold in [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]:
    detected = exact_matches | {
        p for p, coverage in orb_matches
        if coverage >= threshold
    }

    tp = len(detected & positive)
    fp = len(detected - positive)
    fn = len(positive - detected)
    tn = total_pairs - tp - fp - fn

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    print(
        f"Threshold: {threshold:.2f} | "
        f"TP: {tp:3} | FP: {fp:3} | "
        f"FN: {fn:3} | TN: {tn:3} | "
        f"Precision: {precision:.4f} | "
        f"Recall: {recall:.4f} | "
        f"F1: {f1:.4f}"
    )
