
import json
from pathlib import Path

from detection.evaluate_competitive_narratives import NARRATIVE_QUERIES
from detection.narrative_rule_engine import classify_with_evidence
from processing.hybrid_search import semantic_search


BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "sample_data" / "narrative_holdout_set.json"

THRESHOLD = 0.50
CATEGORIES = list(NARRATIVE_QUERIES.keys())


def load_dataset():
    with open(DATASET_PATH, "r", encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list) or not records:
        raise ValueError("Holdout dataset is empty or invalid.")

    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate record IDs found.")

    for record in records:
        if "text" not in record or "expected_narratives" not in record:
            raise ValueError(f"Missing fields in record: {record.get('id')}")

        unknown = set(record["expected_narratives"]) - set(CATEGORIES)
        if unknown:
            raise ValueError(
                f"Unknown narrative labels in {record['id']}: {unknown}"
            )

    return records


def calculate_metrics(expected, predicted):
    tp = fp = fn = 0

    for actual, detected in zip(expected, predicted):
        actual = set(actual)
        detected = set(detected)

        tp += len(actual & detected)
        fp += len(detected - actual)
        fn += len(actual - detected)

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    category_f1 = {}

    for category in CATEGORIES:
        c_tp = c_fp = c_fn = 0

        for actual, detected in zip(expected, predicted):
            actual = set(actual)
            detected = set(detected)

            if category in actual and category in detected:
                c_tp += 1
            elif category not in actual and category in detected:
                c_fp += 1
            elif category in actual and category not in detected:
                c_fn += 1

        c_precision = c_tp / (c_tp + c_fp) if c_tp + c_fp else 0
        c_recall = c_tp / (c_tp + c_fn) if c_tp + c_fn else 0
        c_f1 = (
            2 * c_precision * c_recall / (c_precision + c_recall)
            if c_precision + c_recall else 0
        )

        category_f1[category] = {
            "precision": c_precision,
            "recall": c_recall,
            "f1": c_f1,
            "tp": c_tp,
            "fp": c_fp,
            "fn": c_fn
        }

    macro_f1 = sum(
        values["f1"] for values in category_f1.values()
    ) / len(CATEGORIES)

    exact_matches = sum(
        set(actual) == set(detected)
        for actual, detected in zip(expected, predicted)
    )

    return {
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": f1,
        "macro_f1": macro_f1,
        "exact_matches": exact_matches,
        "exact_match_accuracy": exact_matches / len(expected),
        "category_metrics": category_f1
    }


def main():
    records = load_dataset()

    print("=" * 65)
    print("SOCIALWATCH - UNSEEN NARRATIVE HOLDOUT EVALUATION")
    print("=" * 65)
    print(f"Dataset records: {len(records)}")
    print(f"Classification threshold: {THRESHOLD}")
    print("Mode: Semantic-only vs Hybrid")
    print("")

    # Calculate semantic scores using the same query set and
    # semantic-search implementation used by the challenge evaluator.
    semantic_scores = {record["id"]: {} for record in records}

    for category, queries in NARRATIVE_QUERIES.items():
        query_results = []

        for query in queries:
            scores = semantic_search(query, records)
            query_results.append(scores)

        for index, record in enumerate(records):
            semantic_scores[record["id"]][category] = max(
                float(result[index]) for result in query_results
            )

    expected_labels = []
    semantic_predictions = []
    hybrid_predictions = []
    detailed_results = []

    for record in records:
        record_id = record["id"]
        text = record["text"]
        expected = set(record["expected_narratives"])
        scores = semantic_scores[record_id]

        semantic_predicted = {
            category
            for category, score in scores.items()
            if score >= THRESHOLD
        }

        hybrid_result = classify_with_evidence(
            text,
            scores,
            threshold=THRESHOLD
        )

        hybrid_predicted = set(hybrid_result["predicted"])

        expected_labels.append(expected)
        semantic_predictions.append(semantic_predicted)
        hybrid_predictions.append(hybrid_predicted)

        detailed_results.append({
            "id": record_id,
            "text": text,
            "expected": sorted(expected),
            "semantic_only": sorted(semantic_predicted),
            "hybrid": sorted(hybrid_predicted),
            "scores": scores,
            "needs_review": hybrid_result.get("needs_review", False),
            "semantic_margin": hybrid_result.get("semantic_margin")
        })

    semantic_metrics = calculate_metrics(
        expected_labels, semantic_predictions
    )

    hybrid_metrics = calculate_metrics(
        expected_labels, hybrid_predictions
    )

    def print_metrics(name, metrics):
        print(f"\n{name}")
        print("-" * 50)
        print(f"Micro Precision:       {metrics['micro_precision']:.4f}")
        print(f"Micro Recall:          {metrics['micro_recall']:.4f}")
        print(f"Micro F1:              {metrics['micro_f1']:.4f}")
        print(f"Macro F1:              {metrics['macro_f1']:.4f}")
        print(
            f"Exact Match:           "
            f"{metrics['exact_matches']}/{len(records)} "
            f"({metrics['exact_match_accuracy']:.2%})"
        )

        print("\nPer-category results:")
        for category, values in metrics["category_metrics"].items():
            print(
                f"{category}: "
                f"P={values['precision']:.3f}, "
                f"R={values['recall']:.3f}, "
                f"F1={values['f1']:.3f}, "
                f"TP={values['tp']}, "
                f"FP={values['fp']}, "
                f"FN={values['fn']}"
            )

    print_metrics("SEMANTIC-ONLY RESULTS", semantic_metrics)
    print_metrics("HYBRID RESULTS", hybrid_metrics)

    neutral_indices = [
        index for index, labels in enumerate(expected_labels)
        if not labels
    ]

    neutral_fp = sum(
        bool(hybrid_predictions[index])
        for index in neutral_indices
    )

    print("\nNEUTRAL RECORD CHECK")
    print("-" * 50)
    print(f"Neutral records: {len(neutral_indices)}")
    print(f"Neutral false positives: {neutral_fp}")

    semantic_errors = []
    hybrid_errors = []
    corrected = 0
    new_errors = 0

    for result in detailed_results:
        expected = set(result["expected"])
        semantic = set(result["semantic_only"])
        hybrid = set(result["hybrid"])

        if semantic != expected:
            semantic_errors.append(result["id"])

        if hybrid != expected:
            hybrid_errors.append(result["id"])

        if semantic != expected and hybrid == expected:
            corrected += 1

        if semantic == expected and hybrid != expected:
            new_errors += 1

    print("\nERROR COMPARISON")
    print("-" * 50)
    print(f"Semantic-only errors: {len(semantic_errors)}")
    print(f"Hybrid errors: {len(hybrid_errors)}")
    print(f"Errors corrected by hybrid: {corrected}")
    print(f"New errors introduced by hybrid: {new_errors}")

    print("\nRECORD-LEVEL HYBRID ERRORS")
    print("-" * 50)

    if not hybrid_errors:
        print("No hybrid classification errors.")
    else:
        for result in detailed_results:
            if result["id"] in hybrid_errors:
                print(f"\nID: {result['id']}")
                print(f"Text: {result['text']}")
                print(f"Expected: {result['expected']}")
                print(f"Hybrid: {result['hybrid']}")
                print(
                    "Scores:",
                    {
                        key: round(value, 4)
                        for key, value in result["scores"].items()
                    }
                )
                print(f"Needs analyst review: {result['needs_review']}")

    output_path = (
        BASE_DIR / "exports" / "unseen_narrative_holdout_results.json"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output = {
        "dataset": DATASET_PATH.name,
        "records": len(records),
        "threshold": THRESHOLD,
        "semantic_only": semantic_metrics,
        "hybrid": hybrid_metrics,
        "neutral_false_positives": neutral_fp,
        "semantic_errors": semantic_errors,
        "hybrid_errors": hybrid_errors,
        "corrected_by_hybrid": corrected,
        "new_errors_from_hybrid": new_errors,
        "record_results": detailed_results
    }

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4, ensure_ascii=False)

    print("\n" + "=" * 65)
    print("EVALUATION COMPLETED")
    print(f"Detailed results saved to: {output_path}")
    print("=" * 65)


if __name__ == "__main__":
    main()
