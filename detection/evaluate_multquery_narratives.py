
import json
from pathlib import Path

from database.db import get_connection
from processing.hybrid_search import semantic_search


INVESTIGATION_ID = 2
GROUND_TRUTH_PATH = Path("sample_data/ground_truth.json")

# One baseline query and one additional query for each narrative.
NARRATIVE_QUERIES = {
    "financial_instability": [
        "The bank is facing financial difficulties and its financial stability is being questioned.",
        "People are concerned about the bank's financial position, solvency, or ability to remain financially stable.",
    ],
    "withdrawal_panic": [
        "Customers are being urged or warned to withdraw their deposits or savings from the bank.",
        "Withdraw your money from the bank immediately. Do not keep your savings in this bank.",
    ],
    "service_disruption": [
        "Customers cannot access online or mobile banking because the bank's services are unavailable or experiencing an outage.",
        "The banking app, login, transactions, or digital banking services are failing or disrupted.",
    ],
    "customer_support": [
        "Customers are complaining about poor customer service or seeking help from the bank's support team.",
        "Customers are waiting for responses, assistance, or resolution from the bank's customer support.",
    ],
}

THRESHOLDS = [
    0.30, 0.35, 0.40, 0.45, 0.50, 0.55,
    0.60, 0.65, 0.70, 0.75, 0.80
]


def load_evaluation_data():
    if not GROUND_TRUTH_PATH.exists():
        raise FileNotFoundError(
            f"Ground-truth file not found: {GROUND_TRUTH_PATH}"
        )

    ground_truth = json.loads(
        GROUND_TRUTH_PATH.read_text(encoding="utf-8")
    )

    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT post_id, external_post_id, text, platform, username
            FROM posts
            WHERE investigation_id = ?
              AND source_type = 'synthetic'
            """,
            (INVESTIGATION_ID,)
        ).fetchall()
    finally:
        connection.close()

    posts_by_external_id = {}

    for row in rows:
        post = dict(row)
        external_id = post["external_post_id"]

        if external_id in posts_by_external_id:
            raise ValueError(
                f"Duplicate database identifier: {external_id}"
            )

        posts_by_external_id[external_id] = post

    missing = sorted(
        set(ground_truth) - set(posts_by_external_id)
    )

    if missing:
        raise ValueError(
            f"Ground-truth IDs missing from database: {missing[:10]}"
        )

    # Only the original labelled 200 posts are evaluated.
    posts = [
        posts_by_external_id[external_id]
        for external_id in ground_truth
    ]

    if len(posts) != len(ground_truth):
        raise ValueError("Ground-truth mapping count mismatch.")

    for external_id, post in zip(ground_truth, posts):
        post["narrative"] = ground_truth[external_id]["narrative"]

    return posts


def calculate_metrics(actual, scores, threshold):
    predicted = [score >= threshold for score in scores]

    tp = sum(a and p for a, p in zip(actual, predicted))
    fp = sum((not a) and p for a, p in zip(actual, predicted))
    fn = sum(a and (not p) for a, p in zip(actual, predicted))
    tn = sum((not a) and (not p) for a, p in zip(actual, predicted))

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall
        else 0.0
    )

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def evaluate_method(actual, scores):
    results = []

    for threshold in THRESHOLDS:
        metrics = calculate_metrics(
            actual, scores, threshold
        )
        results.append((threshold, metrics))

    # Select the highest F1; break ties using precision,
    # then the higher threshold.
    best = max(
        results,
        key=lambda item: (
            item[1]["f1"],
            item[1]["precision"],
            item[0]
        )
    )

    return results, best


def main():
    print("\nSOCIALWATCH - NARRATIVE RETRIEVAL EVALUATION")
    print("=" * 55)

    posts = load_evaluation_data()

    print("Investigation ID:", INVESTIGATION_ID)
    print("Labelled posts:", len(posts))
    print("Narrative categories:", len(NARRATIVE_QUERIES))
    print("Evaluation scope: Original ground-truth posts only")

    texts = [post["text"] for post in posts]

    score_results = {}

    for narrative, queries in NARRATIVE_QUERIES.items():
        print(f"\nEvaluating: {narrative}")

        # First query is the single-query baseline.
        baseline_scores = semantic_search(
            queries[0], posts
        )

        # Multi-query score is the maximum similarity
        # across the two descriptions.
        additional_scores = semantic_search(
            queries[1], posts
        )

        multi_scores = [
            max(first, second)
            for first, second in zip(
                baseline_scores, additional_scores
            )
        ]

        actual = [
            post["narrative"] == narrative
            for post in posts
        ]

        score_results[narrative] = {
            "actual": actual,
            "baseline": baseline_scores,
            "multi": multi_scores,
        }

    print("\n\nEVALUATION SUMMARY")
    print("=" * 75)

    for narrative, data in score_results.items():
        baseline_results, baseline_best = evaluate_method(
            data["actual"], data["baseline"]
        )

        multi_results, multi_best = evaluate_method(
            data["actual"], data["multi"]
        )

        baseline_threshold, baseline_metrics = baseline_best
        multi_threshold, multi_metrics = multi_best

        print(f"\nNARRATIVE: {narrative}")
        print("Actual positive posts:", sum(data["actual"]))

        print("\nSingle-query best result:")
        print("  Threshold:", baseline_threshold)
        print("  Precision:", round(baseline_metrics["precision"], 4))
        print("  Recall:", round(baseline_metrics["recall"], 4))
        print("  F1:", round(baseline_metrics["f1"], 4))
        print(
            "  TP / FP / FN / TN:",
            baseline_metrics["tp"],
            baseline_metrics["fp"],
            baseline_metrics["fn"],
            baseline_metrics["tn"]
        )

        print("\nMulti-query best result:")
        print("  Threshold:", multi_threshold)
        print("  Precision:", round(multi_metrics["precision"], 4))
        print("  Recall:", round(multi_metrics["recall"], 4))
        print("  F1:", round(multi_metrics["f1"], 4))
        print(
            "  TP / FP / FN / TN:",
            multi_metrics["tp"],
            multi_metrics["fp"],
            multi_metrics["fn"],
            multi_metrics["tn"]
        )

        print("\nThreshold comparison (F1):")
        for (threshold, base), (_, multi) in zip(
            baseline_results, multi_results
        ):
            print(
                f"  {threshold:.2f} | "
                f"Single: {base['f1']:.4f} | "
                f"Multi: {multi['f1']:.4f}"
            )

    print("\n\nEVALUATION COMPLETE")
    print(
        "Note: Best thresholds are exploratory because they are "
        "selected and evaluated on the same synthetic dataset."
    )
    print(
        "These results do not establish real-world performance."
    )


if __name__ == "__main__":
    main()
