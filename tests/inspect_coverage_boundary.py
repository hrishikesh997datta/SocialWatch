
import json
import os

with open("exports/image_similarity/image_similarity_results.json", encoding="utf-8") as f:
    results = json.load(f)

with open("sample_data/image_reuse_test/ground_truth.json", encoding="utf-8") as f:
    gt = json.load(f)


def pair(a, b):
    return tuple(sorted((
        os.path.basename(a).casefold(),
        os.path.basename(b).casefold()
    )))


positive = {
    pair(x["image_a"], x["image_b"])
    for x in gt["expected_positive_pairs"]
}

true_orb = []
false_orb = []

for item in results["matches"]:
    if item.get("match_type") != "ORB_RANSAC":
        continue

    coverage = item.get("orb_keypoint_coverage", 0)
    record = (
        coverage,
        os.path.basename(item["image_a"]),
        os.path.basename(item["image_b"])
    )

    if pair(item["image_a"], item["image_b"]) in positive:
        true_orb.append(record)
    else:
        false_orb.append(record)

print("GENUINE ORB MATCHES:", len(true_orb))
print("FALSE ORB MATCHES:", len(false_orb))

print("\nGENUINE MATCHES WITH LOWEST COVERAGE:")
for x in sorted(true_orb)[:10]:
    print(f"{x[0]:.4f} | {x[1]} | {x[2]}")

print("\nFALSE MATCHES WITH HIGHEST COVERAGE:")
for x in sorted(false_orb, reverse=True)[:10]:
    print(f"{x[0]:.4f} | {x[1]} | {x[2]}")

print("\nBOUNDARY SUMMARY:")
if true_orb:
    print("Lowest genuine ORB coverage:", round(min(x[0] for x in true_orb), 4))
if false_orb:
    print("Highest false ORB coverage:", round(max(x[0] for x in false_orb), 4))
