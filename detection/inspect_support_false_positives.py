
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
    NARRATIVE_QUERIES
)
from processing.hybrid_search import semantic_search

SUPPORT_QUERIES = [
    "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
    "A customer is requesting support to resolve an unresolved banking problem or service issue."
]


def main():
    posts = load_labelled_posts()

    categories = list(NARRATIVE_QUERIES.keys())
    scores_by_category = {}

    print("\nINSPECTING REVISED CUSTOMER SUPPORT CLASSIFICATION")
    print("=" * 65)

    for category in categories:
        queries = (
            SUPPORT_QUERIES
            if category == "customer_support"
            else NARRATIVE_QUERIES[category]
        )

        query_scores = [
            semantic_search(query, posts)
            for query in queries
        ]

        scores_by_category[category] = [
            max(scores[i] for scores in query_scores)
            for i in range(len(posts))
        ]

    false_positives = []

    for i, post in enumerate(posts):
        scores = {
            category: scores_by_category[category][i]
            for category in categories
        }

        predicted = max(scores, key=scores.get)

        if (
            predicted == "customer_support"
            and post["actual"] != "customer_support"
        ):
            false_positives.append((post, scores))

    print(f"\nFalse positives: {len(false_positives)}")

    for post, scores in false_positives:
        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        print("\n" + "-" * 65)
        print(f"Post ID: {post['external_post_id']}")
        print(f"Actual narrative: {post['actual']}")
        print(f"Predicted narrative: {ranked[0][0]}")
        print(f"Text: {post['text']}")

        print("Category scores:")
        for category, score in ranked:
            print(f"  {category}: {score:.4f}")

    print("\nFALSE POSITIVE INSPECTION COMPLETE")


if __name__ == "__main__":
    main()
