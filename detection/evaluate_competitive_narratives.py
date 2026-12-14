
import json
from collections import Counter
from pathlib import Path

from database.db import get_connection
from processing.hybrid_search import semantic_search

INVESTIGATION_ID = 2

NARRATIVE_QUERIES = {
    "financial_instability": [
        "Claims that the bank is financially unstable, losing money, or facing insolvency.",
        "Reports questioning the bank's financial health, liquidity, or ability to meet obligations."
    ],
    "withdrawal_panic": [
        "Messages urging customers to withdraw their money or move their deposits out of the bank.",
        "Warnings telling people not to keep savings in the bank and to withdraw funds immediately."
    ],
    "service_disruption": [
        "Reports that the bank's mobile application, website, login, payments, or banking services are unavailable or failing.",
        "Customers reporting technical problems, failed transactions, outages, or inability to access banking services."
    ],
    "customer_support": [
        "Customers asking for assistance, contacting support, seeking help, or requesting resolution of a banking issue.",
        "Complaints about customer service, unanswered queries, or requests for help from the bank."
    ]
}


def load_ground_truth():
    path = Path("sample_data/ground_truth.json")

    if not path.exists():
        raise FileNotFoundError(f"Ground truth file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        records = data

    elif isinstance(data, dict):
        if isinstance(data.get("posts"), list):
            records = data["posts"]

        elif isinstance(data.get("ground_truth"), list):
            records = data["ground_truth"]

        else:
            records = []
            for post_id, details in data.items():
                if isinstance(details, dict):
                    record = details.copy()
                    record.setdefault("post_id", post_id)
                    records.append(record)
    else:
        raise ValueError("Unsupported ground truth JSON structure.")

    labels = {}

    for item in records:
        post_id = (
            item.get("post_id")
            or item.get("external_post_id")
            or item.get("id")
        )
        narrative = item.get("narrative")

        if post_id and narrative:
            labels[post_id] = narrative

    if not labels:
        raise ValueError(
            "No labels loaded. Ground truth JSON structure needs inspection."
        )

    print(f"Ground-truth labels loaded: {len(labels)}")
    return labels


def load_labelled_posts():
    ground_truth = load_ground_truth()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT external_post_id, text
            FROM posts
            WHERE investigation_id = ?
              AND source_type = 'synthetic'
            """,
            (INVESTIGATION_ID,)
        ).fetchall()

    posts = []

    for row in rows:
        external_id = row["external_post_id"]

        if external_id in ground_truth:
            posts.append({
                "external_post_id": external_id,
                "text": row["text"],
                "actual": ground_truth[external_id]
            })

    if len(posts) != len(ground_truth):
        raise ValueError(
            f"Mapping mismatch: {len(posts)} posts matched "
            f"against {len(ground_truth)} ground-truth labels."
        )

    return posts


def calculate_metrics(actual, predicted, category):
    tp = sum(
        a == category and p == category
        for a, p in zip(actual, predicted)
    )

    fp = sum(
        a != category and p == category
        for a, p in zip(actual, predicted)
    )

    fn = sum(
        a == category and p != category
        for a, p in zip(actual, predicted)
    )

    tn = sum(
        a != category and p != category
        for a, p in zip(actual, predicted)
    )

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    return {
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1
    }


def main():
    print("\nSOCIALWATCH - COMPETITIVE NARRATIVE CLASSIFICATION")
    print("=" * 65)

    posts = load_labelled_posts()

    print(f"Ground-truth posts matched: {len(posts)}")

    actual = [post["actual"] for post in posts]
    categories = list(NARRATIVE_QUERIES.keys())

    category_scores = {}

    for category, queries in NARRATIVE_QUERIES.items():
        print(f"\nScoring category: {category}")

        query_scores = []

        for query in queries:
            scores = semantic_search(query, posts)
            query_scores.append(scores)

        category_scores[category] = [
            max(scores[index] for scores in query_scores)
            for index in range(len(posts))
        ]

    predicted = []

    for index in range(len(posts)):
        best_category = max(
            categories,
            key=lambda category: category_scores[category][index]
        )
        predicted.append(best_category)

    print("\nCLASSIFICATION DISTRIBUTION")
    print("-" * 65)
    print("Actual:", dict(Counter(actual)))
    print("Predicted:", dict(Counter(predicted)))

    print("\nPER-CATEGORY METRICS")
    print("-" * 65)

    results = {}

    for category in categories:
        metrics = calculate_metrics(actual, predicted, category)
        results[category] = metrics

        print(f"\n{category}")
        print(
            f"TP={metrics['TP']} FP={metrics['FP']} "
            f"FN={metrics['FN']} TN={metrics['TN']}"
        )
        print(
            f"Precision={metrics['precision']:.4f} "
            f"Recall={metrics['recall']:.4f} "
            f"F1={metrics['f1']:.4f}"
        )

    correct = sum(
        a == p for a, p in zip(actual, predicted)
    )

    accuracy = correct / len(actual)

    macro_f1 = sum(
        results[category]["f1"] for category in categories
    ) / len(categories)

    print("\nOVERALL RESULTS")
    print("-" * 65)
    print(f"Correct classifications: {correct}/{len(posts)}")
    print(f"Accuracy: {accuracy:.4f}")
    print(f"Macro F1: {macro_f1:.4f}")

    print("\nCONFUSION MATRIX")
    print("Rows = Actual | Columns = Predicted")
    print("-" * 65)

    print("Actual/Predicted".ljust(25), end="")
    for category in categories:
        print(category[:13].ljust(16), end="")
    print()

    for actual_category in categories:
        print(actual_category.ljust(25), end="")

        for predicted_category in categories:
            count = sum(
                a == actual_category and p == predicted_category
                for a, p in zip(actual, predicted)
            )
            print(str(count).ljust(16), end="")

        print()

    print("\nAMBIGUOUS CLASSIFICATIONS")
    print("-" * 65)

    ambiguous = []

    for index, post in enumerate(posts):
        ranked = sorted(
            [
                (category, category_scores[category][index])
                for category in categories
            ],
            key=lambda item: item[1],
            reverse=True
        )

        margin = ranked[0][1] - ranked[1][1]

        if margin < 0.05:
            ambiguous.append((post, ranked, margin))

    print(f"Top-two score margin below 0.05: {len(ambiguous)}")

    for post, ranked, margin in ambiguous[:15]:
        print(f"\nID: {post['external_post_id']}")
        print(f"Actual: {post['actual']}")
        print(f"Predicted: {ranked[0][0]}")
        print(
            f"Top scores: {ranked[0][1]:.4f}, "
            f"{ranked[1][1]:.4f}"
        )
        print(f"Margin: {margin:.4f}")
        print(f"Text: {post['text']}")

    print("\nEVALUATION COMPLETE")
    print("Exploratory evaluation using synthetic ground-truth data.")


if __name__ == "__main__":
    main()
