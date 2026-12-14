
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
    calculate_metrics,
    NARRATIVE_QUERIES
)
from processing.hybrid_search import semantic_search

SUPPORT_QUERY_SETS = {
    "current": NARRATIVE_QUERIES["customer_support"],

    "revised": [
        "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
        "A customer is requesting support to resolve an unresolved banking problem or service issue."
    ],

    "specific": [
        "Customers are contacting the bank's helpline, customer service department, or support team to request assistance.",
        "Customers are complaining that the bank has not responded to their support request or service complaint."
    ]
}


def main():
    print("\nSOCIALWATCH - CUSTOMER SUPPORT QUERY EXPERIMENT")
    print("=" * 65)

    posts = load_labelled_posts()
    actual = [post["actual"] for post in posts]

    categories = list(NARRATIVE_QUERIES.keys())

    # Keep the other three categories unchanged.
    fixed_scores = {}

    for category in categories:
        if category == "customer_support":
            continue

        query_scores = [
            semantic_search(query, posts)
            for query in NARRATIVE_QUERIES[category]
        ]

        fixed_scores[category] = [
            max(scores[i] for scores in query_scores)
            for i in range(len(posts))
        ]

    for set_name, queries in SUPPORT_QUERY_SETS.items():
        print(f"\nQUERY SET: {set_name}")
        print("-" * 65)

        support_query_scores = [
            semantic_search(query, posts)
            for query in queries
        ]

        support_scores = [
            max(scores[i] for scores in support_query_scores)
            for i in range(len(posts))
        ]

        predicted = []

        for i in range(len(posts)):
            scores = {
                category: fixed_scores[category][i]
                for category in fixed_scores
            }

            scores["customer_support"] = support_scores[i]

            predicted.append(max(scores, key=scores.get))

        metrics = calculate_metrics(
            actual,
            predicted,
            "customer_support"
        )

        correct = sum(
            a == p for a, p in zip(actual, predicted)
        )

        print(f"Accuracy: {correct / len(posts):.4f}")
        print(f"Support TP: {metrics['TP']}")
        print(f"Support FP: {metrics['FP']}")
        print(f"Support FN: {metrics['FN']}")
        print(f"Support precision: {metrics['precision']:.4f}")
        print(f"Support recall: {metrics['recall']:.4f}")
        print(f"Support F1: {metrics['f1']:.4f}")

        print("\nMisclassified customer-support examples:")

        count = 0

        for i, post in enumerate(posts):
            if (
                post["actual"] == "customer_support"
                and predicted[i] != "customer_support"
            ):
                print(
                    f"{post['external_post_id']} | "
                    f"Predicted: {predicted[i]} | "
                    f"Support score: {support_scores[i]:.4f} | "
                    f"Text: {post['text']}"
                )

                count += 1

                if count == 5:
                    break

    print("\nEXPERIMENT COMPLETE")
    print("No production thresholds or modules were modified.")


if __name__ == "__main__":
    main()
