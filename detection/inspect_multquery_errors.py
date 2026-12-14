
import json
from pathlib import Path

from database.db import get_connection
from processing.hybrid_search import semantic_search


GROUND_TRUTH_PATH = Path("sample_data/ground_truth.json")
INVESTIGATION_ID = 2

QUERIES = {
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

# Thresholds observed in the previous evaluation.
THRESHOLDS = {
    "financial_instability": 0.50,
    "withdrawal_panic": 0.55,
    "service_disruption": 0.45,
    "customer_support": 0.45,
}


def main():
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

    posts_by_id = {
        row["external_post_id"]: dict(row)
        for row in rows
    }

    missing = set(ground_truth) - set(posts_by_id)

    if missing:
        raise ValueError(
            f"Missing ground-truth records: {sorted(missing)[:10]}"
        )

    posts = []

    for external_id, label in ground_truth.items():
        post = posts_by_id[external_id]
        post["narrative"] = label["narrative"]
        posts.append(post)

    print("\nSOCIALWATCH - MULTI-QUERY ERROR INSPECTION")
    print("=" * 65)
    print("Labelled posts:", len(posts))

    for narrative, queries in QUERIES.items():
        print("\n" + "=" * 65)
        print("NARRATIVE:", narrative)

        first_scores = semantic_search(queries[0], posts)
        second_scores = semantic_search(queries[1], posts)

        threshold = THRESHOLDS[narrative]

        print("Threshold:", threshold)

        false_positives = []
        false_negatives = []

        for post, first, second in zip(
            posts, first_scores, second_scores
        ):
            score = max(first, second)

            actual_positive = post["narrative"] == narrative
            predicted_positive = score >= threshold

            if predicted_positive and not actual_positive:
                false_positives.append(
                    (post, score, first, second)
                )

            elif actual_positive and not predicted_positive:
                false_negatives.append(
                    (post, score, first, second)
                )

        print("\nFALSE POSITIVES:", len(false_positives))

        for post, score, first, second in false_positives[:10]:
            print(
                f"\nID: {post['post_id']} | "
                f"Actual: {post['narrative']} | "
                f"Max: {score:.4f} | "
                f"Q1: {first:.4f} | Q2: {second:.4f}"
            )
            print("Text:", post["text"])

        print("\nFALSE NEGATIVES:", len(false_negatives))

        for post, score, first, second in false_negatives[:10]:
            print(
                f"\nID: {post['post_id']} | "
                f"Actual: {post['narrative']} | "
                f"Max: {score:.4f} | "
                f"Q1: {first:.4f} | Q2: {second:.4f}"
            )
            print("Text:", post["text"])

        if not false_positives:
            print("No false positives.")

        if not false_negatives:
            print("No false negatives.")

    print("\nERROR INSPECTION COMPLETE")


if __name__ == "__main__":
    main()
