
from detection.evaluate_competitive_narratives import (
    load_labelled_posts,
    NARRATIVE_QUERIES
)
from processing.hybrid_search import semantic_search


# Retain the best-performing query combination from our previous experiment.
QUERY_SET = {
    category: queries[:]
    for category, queries in NARRATIVE_QUERIES.items()
}

QUERY_SET["customer_support"] = [
    "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
    "A customer is requesting support to resolve an unresolved banking problem or service issue."
]

REVIEW_THRESHOLDS = [0.02, 0.03, 0.05, 0.10]


def main():
    posts = load_labelled_posts()
    categories = list(QUERY_SET.keys())

    print("\nSOCIALWATCH - NARRATIVE ANALYST REVIEW EVALUATION")
    print("=" * 70)
    print(f"Labelled posts: {len(posts)}")

    # Calculate semantic scores for every category.
    scores_by_category = {}

    for category, queries in QUERY_SET.items():
        print(f"\nScoring: {category}")

        query_results = [
            semantic_search(query, posts)
            for query in queries
        ]

        scores_by_category[category] = [
            max(result[i] for result in query_results)
            for i in range(len(posts))
        ]

    # Determine the primary prediction and score margin.
    records = []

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
        margin = ranked[0][1] - ranked[1][1]
        is_error = predicted != post["actual"]

        records.append({
            "post_id": post["external_post_id"],
            "actual": post["actual"],
            "predicted": predicted,
            "margin": margin,
            "is_error": is_error
        })

    total_errors = sum(record["is_error"] for record in records)

    print("\nBASELINE")
    print("-" * 70)
    print(f"Total posts: {len(records)}")
    print(f"Classification errors: {total_errors}")
    print(f"Correct classifications: {len(records) - total_errors}")

    print("\nTHRESHOLD COMPARISON")
    print("-" * 70)

    for threshold in REVIEW_THRESHOLDS:
        flagged = [
            record for record in records
            if record["margin"] < threshold
        ]

        flagged_errors = sum(
            record["is_error"] for record in flagged
        )

        flagged_correct = len(flagged) - flagged_errors
        residual_errors = total_errors - flagged_errors

        review_precision = (
            flagged_errors / len(flagged)
            if flagged else 0
        )

        error_capture = (
            flagged_errors / total_errors
            if total_errors else 0
        )

        print(f"\nReview threshold: {threshold:.2f}")
        print(f"Posts sent for review: {len(flagged)}")
        print(f"Incorrect predictions captured: {flagged_errors}")
        print(f"Correct predictions sent for review: {flagged_correct}")
        print(f"Errors remaining outside review: {residual_errors}")
        print(f"Review queue error rate: {review_precision:.4f}")
        print(f"Classification error capture rate: {error_capture:.4f}")

    print("\nEVALUATION COMPLETE")
    print("Experimental evaluation only; no production modules modified.")


if __name__ == "__main__":
    main()
