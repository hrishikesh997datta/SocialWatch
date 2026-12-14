
import json
import os

results_path = "exports/image_similarity/image_similarity_results.json"
ground_truth_path = "sample_data/image_reuse_test/ground_truth.json"

with open(results_path, encoding="utf-8") as f:
    results = json.load(f)

with open(ground_truth_path, encoding="utf-8") as f:
    ground_truth = json.load(f)


def make_pair(path_a, path_b):
    return tuple(sorted((
        os.path.basename(path_a).casefold(),
        os.path.basename(path_b).casefold()
    )))


positive_pairs = {
    make_pair(item["image_a"], item["image_b"])
    for item in ground_truth["expected_positive_pairs"]
}

all_detected = {
    make_pair(item["image_a"], item["image_b"])
    for item in results["matches"]
}

verified = {
    make_pair(item["image_a"], item["image_b"])
    for item in results["matches"]
    if item.get("match_type") in ("SHA256", "ORB_RANSAC")
}

review = all_detected - verified

total_pairs = (
    ground_truth["summary"]["expected_positive_pairs"]
    + ground_truth["summary"]["expected_negative_pairs"]
)


def evaluate(label, detected):
    tp = len(detected & positive_pairs)
    fp = len(detected - positive_pairs)
    fn = len(positive_pairs - detected)
    tn = total_pairs - tp - fp - fn

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    print(f"\n{label}")
    print("TP:", tp)
    print("FP:", fp)
    print("FN:", fn)
    print("TN:", tn)
    print("Precision:", round(precision, 4))
    print("Recall:", round(recall, 4))
    print("F1:", round(f1, 4))


print("Ground-truth positive pairs:", len(positive_pairs))
print("Total possible pairs:", total_pairs)
print("All engine output pairs:", len(all_detected))
print("Verified pairs:", len(verified))
print("Review candidates:", len(review))

evaluate("ALL OUTPUT", all_detected)
evaluate("VERIFIED ONLY", verified)
