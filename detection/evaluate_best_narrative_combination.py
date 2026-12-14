
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
    calculate_metrics,
    NARRATIVE_QUERIES
)
from processing.hybrid_search import semantic_search


QUERY_SET = {
    category: queries[:]
    for category, queries in NARRATIVE_QUERIES.items()
}

QUERY_SET["customer_support"] = [
    "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
    "A customer is requesting support to resolve an unresolved banking problem or service issue."
]


def main():
    print("\nSOCIALWATCH - BEST NARRATIVE QUERY COMBINATION")
    print("=" * 65)

    posts = load_labelled_posts()
    actual = [post["actual"] for post in posts]

    categories = list(QUERY_SET.keys())
    category_scores = {}

    for category, queries in QUERY_SET.items():
        print(f"\nScoring: {category}")

        results = [
            semantic_search(query, posts)
            for query in queries
        ]

        category_scores[category] = [
            max(scores[i] for scores in results)
            for i in range(len(posts))
        ]

    predicted = []

    for i in range(len(posts)):
        predicted.append(
            max(
                categories,
                key=lambda category: category_scores[category][i]
            )
        )

    correct = sum(
        a == p for a, p in zip(actual, predicted)
    )

    print("\nOVERALL RESULTS")
    print("-" * 65)
    print(f"Correct: {correct}/{len(posts)}")
    print(f"Accuracy: {correct / len(posts):.4f}")

    f1_values = []

    print("\nCATEGORY METRICS")

    for category in categories:
        metrics = calculate_metrics(
            actual, predicted, category
        )

        f1_values.append(metrics["f1"])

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

    print(f"\nMacro F1: {sum(f1_values) / len(f1_values):.4f}")

    print("\nCONFUSION MATRIX")
    print("Rows = Actual | Columns = Predicted")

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

    print("\nEVALUATION COMPLETE")
    print("Experimental result on synthetic ground-truth data.")
    print("No production modules modified.")


if __name__ == "__main__":
    main()
