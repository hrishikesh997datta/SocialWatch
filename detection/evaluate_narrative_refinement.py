
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
    calculate_metrics,
    NARRATIVE_QUERIES
)
from processing.hybrid_search import semantic_search

QUERY_SETS = {
    "baseline": {
        category: queries[:]
        for category, queries in NARRATIVE_QUERIES.items()
    },

    "refined": {
        **{
            category: queries[:]
            for category, queries in NARRATIVE_QUERIES.items()
            if category != "service_disruption"
        },
        "service_disruption": [
            "The bank's digital banking service, mobile application, website, login system, or payment system is technically unavailable or malfunctioning.",
            "Reports of banking system outages, failed transactions, inaccessible accounts, application errors, or interruption of banking services."
        ]
    }
}


def classify(posts, query_set):
    categories = list(query_set.keys())
    category_scores = {}

    for category, queries in query_set.items():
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

    return predicted, category_scores


def main():
    print("\nSOCIALWATCH - NARRATIVE QUERY REFINEMENT")
    print("=" * 65)

    posts = load_labelled_posts()
    actual = [post["actual"] for post in posts]

    for name, query_set in QUERY_SETS.items():
        print(f"\nEXPERIMENT: {name.upper()}")
        print("-" * 65)

        predicted, scores = classify(posts, query_set)

        correct = sum(
            a == p for a, p in zip(actual, predicted)
        )

        print(f"Accuracy: {correct / len(posts):.4f}")

        for category in query_set:
            metrics = calculate_metrics(
                actual, predicted, category
            )

            print(
                f"{category}: "
                f"Precision={metrics['precision']:.4f}, "
                f"Recall={metrics['recall']:.4f}, "
                f"F1={metrics['f1']:.4f}, "
                f"FP={metrics['FP']}, FN={metrics['FN']}"
            )

        print("\nLogin-problem message classification:")

        for i, post in enumerate(posts):
            if "login problems" in post["text"].lower():
                print(f"Actual: {post['actual']}")
                print(f"Predicted: {predicted[i]}")

                for category in query_set:
                    print(
                        f"{category}: {scores[category][i]:.4f}"
                    )

                break

    print("\nREFINEMENT EXPERIMENT COMPLETE")
    print("No production modules modified.")


if __name__ == "__main__":
    main()
