
import json
import os
from collections import Counter

results_path = "exports/image_similarity/image_similarity_results.json"
ground_truth_path = "sample_data/image_reuse_test/ground_truth.json"

with open(results_path, encoding="utf-8") as f:
    results = json.load(f)

with open(ground_truth_path, encoding="utf-8") as f:
    ground_truth = json.load(f)


def make_pair(a, b):
    return tuple(sorted((
        os.path.basename(a).casefold(),
        os.path.basename(b).casefold()
    )))


positive = {
    make_pair(x["image_a"], x["image_b"])
    for x in ground_truth["expected_positive_pairs"]
}

false_positives = [
    x for x in results["matches"]
    if make_pair(x["image_a"], x["image_b"]) not in positive
]

print("FALSE POSITIVE COUNT:", len(false_positives))

print("\nFALSE POSITIVES BY MATCH TYPE:")
for match_type, count in Counter(
    x.get("match_type", "UNKNOWN") for x in false_positives
).items():
    print(match_type, ":", count)

print("\nFALSE POSITIVE METRICS:")
for item in false_positives[:15]:
    print("-" * 60)
    print("Image A:", os.path.basename(item["image_a"]))
    print("Image B:", os.path.basename(item["image_b"]))
    print("Type:", item.get("match_type"))
    print("pHash distance:", item.get("phash_distance"))
    print("ORB good matches:", item.get("orb_good_matches"))
    print("RANSAC inliers:", item.get("orb_ransac_inliers"))
    print("Inlier ratio:", item.get("orb_inlier_ratio"))
    print("Keypoint coverage:", item.get("orb_keypoint_coverage"))
