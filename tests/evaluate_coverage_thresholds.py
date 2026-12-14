
import json
import itertools
import pandas as pd

GROUND_TRUTH = "sample_data/coordination_visual_ground_truth.json"
MATCHES = "exports/image_similarity/investigation_4/image_similarity_matches.csv"

with open(GROUND_TRUTH, "r", encoding="utf-8") as f:
    ground_truth = json.load(f)

df = pd.read_csv(MATCHES)

visual_sources = ground_truth["visual_ground_truth"]["account_visual_sources"]

account_ids = sorted(int(account_id) for account_id in visual_sources)

expected_pairs = {
    tuple(sorted((int(pair["account_a"]), int(pair["account_b"]))))
    for pair in ground_truth["visual_ground_truth"]["expected_visual_pairs"]
}

all_pairs = set(itertools.combinations(account_ids, 2))

print("Threshold | TP | FP | FN | TN | Precision | Recall | F1")
print("-" * 75)

for threshold in [0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25]:

    predicted_pairs = {
        tuple(sorted((int(row.account_a), int(row.account_b))))
        for row in df.itertuples()
        if row.orb_keypoint_coverage >= threshold
    }

    tp = len(expected_pairs & predicted_pairs)
    fp = len(predicted_pairs - expected_pairs)
    fn = len(expected_pairs - predicted_pairs)
    tn = len(all_pairs - expected_pairs - predicted_pairs)

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    print(
        f"{threshold:.2f} | {tp} | {fp} | {fn} | {tn} | "
        f"{precision:.4f} | {recall:.4f} | {f1:.4f}"
    )
