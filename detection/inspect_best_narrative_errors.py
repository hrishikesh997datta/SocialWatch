
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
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
    posts = load_labelled_posts()
    categories = list(QUERY_SET.keys())
    scores_by_category = {}

    print("\nSOCIALWATCH - BEST NARRATIVE ERROR ANALYSIS")
    print("=" * 65)

    for category, queries in QUERY_SET.items():
        results = [
            semantic_search(query, posts)
            for query in queries
        ]

        scores_by_category[category] = [
            max(scores[i] for scores in results)
            for i in range(len(posts))
        ]

    errors = []

    for i, post in enumerate(posts):
        scores = {
            category: scores_by_category[category][i]
            for category in categories
        }

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        predicted = ranked[0][0]

        if predicted != post["actual"]:
            errors.append((post, ranked))

    print(f"\nTotal classification errors: {len(errors)}")

    for post, ranked in errors:
        print("\n" + "-" * 65)
        print(f"Post ID: {post['external_post_id']}")
        print(f"Actual: {post['actual']}")
        print(f"Predicted: {ranked[0][0]}")
        print(f"Text: {post['text']}")

        print("Category scores:")
        for category, score in ranked:
            print(f"  {category}: {score:.4f}")

        margin = ranked[0][1] - ranked[1][1]
        print(f"Top-two margin: {margin:.4f}")

    print("\nERROR ANALYSIS COMPLETE")


if __name__ == "__main__":
    main()
