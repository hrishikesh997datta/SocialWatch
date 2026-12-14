
from datetime import date

from collectors.synthetic_generator import generate_demo_data
from detection.evaluate_competitive_narratives import NARRATIVE_QUERIES
from processing.hybrid_search import semantic_search


# Use the best-performing query combination from our previous experiment.
QUERY_SET = {
    category: queries[:]
    for category, queries in NARRATIVE_QUERIES.items()
}

QUERY_SET["customer_support"] = [
    "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
    "A customer is requesting support to resolve an unresolved banking problem or service issue."
]

REVIEW_THRESHOLD = 0.03
HOLDOUT_SEED = 20261208


def main():
    print("\nSOCIALWATCH - INDEPENDENT SYNTHETIC HOLDOUT EVALUATION")
    print("=" * 70)

    # Generate a separate dataset in memory. Nothing is written to SQLite.
    dataset = generate_demo_data(
        topic="Acme Bank",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 7),
        seed=HOLDOUT_SEED
    )

    posts = dataset["posts"]
    ground_truth = dataset["ground_truth"]

    labelled_posts = []

    for post in posts:
        post_id = post["external_post_id"]

        labelled_posts.append({
            **post,
            "actual": ground_truth[post_id]["narrative"]
        })

    print(f"Holdout seed: {HOLDOUT_SEED}")
    print(f"Generated posts: {len(labelled_posts)}")
    print(f"Generated accounts: {len(dataset['accounts'])}")
    print("Storage: In memory only")
    print("Source: Synthetic")

    categories = list(QUERY_SET.keys())
    scores_by_category = {}

    # Score each post against each narrative category.
    for category, queries in QUERY_SET.items():
        print(f"\nScoring: {category}")

        query_results = [
            semantic_search(query, labelled_posts)
            for query in queries
        ]

        scores_by_category[category] = [
            max(result[i] for result in query_results)
            for i in range(len(labelled_posts))
        ]

    correct = 0
    errors = 0
    review_count = 0
    captured_errors = 0
    review_correct = 0
    errors_outside_review = 0

    # Category-level metrics.
    metrics = {
        category: {"tp": 0, "fp": 0, "fn": 0}
        for category in categories
    }

    for i, post in enumerate(labelled_posts):
        actual = post["actual"]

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

        is_error = predicted != actual
        send_for_review = margin < REVIEW_THRESHOLD

        if is_error:
            errors += 1
        else:
            correct += 1

        if send_for_review:
            review_count += 1

            if is_error:
                captured_errors += 1
            else:
                review_correct += 1

        elif is_error:
            errors_outside_review += 1

        for category in categories:
            if predicted == category and actual == category:
                metrics[category]["tp"] += 1
            elif predicted == category and actual != category:
                metrics[category]["fp"] += 1
            elif predicted != category and actual == category:
                metrics[category]["fn"] += 1

    total = len(labelled_posts)
    accuracy = correct / total if total else 0

    print("\nOVERALL CLASSIFICATION RESULTS")
    print("-" * 70)
    print(f"Correct: {correct}/{total}")
    print(f"Incorrect: {errors}")
    print(f"Accuracy: {accuracy:.4f}")

    print("\nCATEGORY METRICS")
    print("-" * 70)

    f1_values = []

    for category, values in metrics.items():
        tp = values["tp"]
        fp = values["fp"]
        fn = values["fn"]

        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0

        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0
        )

        f1_values.append(f1)

        print(f"\n{category}")
        print(f"TP={tp} FP={fp} FN={fn}")
        print(f"Precision={precision:.4f}")
        print(f"Recall={recall:.4f}")
        print(f"F1={f1:.4f}")

    macro_f1 = sum(f1_values) / len(f1_values)

    print(f"\nMacro F1: {macro_f1:.4f}")

    print("\nANALYST REVIEW RESULTS")
    print("-" * 70)
    print(f"Review threshold: {REVIEW_THRESHOLD:.2f}")
    print(f"Posts sent for review: {review_count}")
    print(f"Incorrect predictions captured: {captured_errors}")
    print(f"Correct predictions sent for review: {review_correct}")
    print(f"Errors remaining outside review: {errors_outside_review}")

    capture_rate = (
        captured_errors / errors
        if errors else 0
    )

    print(f"Error capture rate: {capture_rate:.4f}")

    print("\nEVALUATION COMPLETE")
    print("Synthetic holdout sample; no database or production modules modified.")
    print("This is not real-world performance validation.")


if __name__ == "__main__":
    main()
