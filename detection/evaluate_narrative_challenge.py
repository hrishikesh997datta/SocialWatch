
import json
import re
from pathlib import Path

from detection.evaluate_competitive_narratives import NARRATIVE_QUERIES
from detection.narrative_rule_engine import classify_with_evidence
from processing.hybrid_search import semantic_search


BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_PATH = BASE_DIR / "sample_data" / "narrative_challenge_set.json"

# Experimental thresholds, not production settings.
THRESHOLDS = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70]

# Retain the previously selected customer-support queries.
QUERY_SET = {
    category: queries[:]
    for category, queries in NARRATIVE_QUERIES.items()
}

QUERY_SET["customer_support"] = [
    "A customer is asking the bank's customer care team for assistance, help, or a response to a complaint.",
    "A customer is requesting support to resolve an unresolved banking problem or service issue."
]

ENTITY_PATTERN = re.compile(
    r"\b(?:Acme\s+Bank|ABK)\b",
    re.IGNORECASE
)


def load_challenge_dataset():
    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Challenge dataset not found: {DATASET_PATH}"
        )

    with DATASET_PATH.open("r", encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list) or not records:
        raise ValueError("Challenge dataset must be a non-empty JSON list.")

    required_fields = {
        "id",
        "text",
        "expected_narratives",
        "organisation_mentioned",
        "test_type"
    }

    seen_ids = set()

    for record in records:
        missing = required_fields - set(record.keys())

        if missing:
            raise ValueError(
                f"Record {record.get('id', 'UNKNOWN')} "
                f"is missing fields: {sorted(missing)}"
            )

        if record["id"] in seen_ids:
            raise ValueError(f"Duplicate record ID: {record['id']}")

        seen_ids.add(record["id"])

        if not isinstance(record["expected_narratives"], list):
            raise ValueError(
                f"Invalid expected_narratives in {record['id']}"
            )

    return records


def calculate_metrics(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return precision, recall, f1


def score_challenge_posts(records):
    categories = list(QUERY_SET.keys())
    scores_by_category = {}

    print("\nSCORING NARRATIVE CATEGORIES")
    print("-" * 70)

    for category, queries in QUERY_SET.items():
        print(f"\nScoring: {category}")

        query_results = [
            semantic_search(query, records)
            for query in queries
        ]

        scores_by_category[category] = [
            max(result[i] for result in query_results)
            for i in range(len(records))
        ]

    return categories, scores_by_category


def get_semantic_predictions(categories, scores, index, threshold):
    return {
        category
        for category in categories
        if scores[category][index] >= threshold
    }


def get_hybrid_predictions(record, categories, scores, index, threshold):
    semantic_scores = {
        category: scores[category][index]
        for category in categories
    }

    result = classify_with_evidence(
        record["text"],
        semantic_scores,
        threshold=threshold
    )

    return set(result["predicted"]), result


def evaluate_predictions(records, categories, predictions, threshold):
    category_metrics = {}

    total_tp = 0
    total_fp = 0
    total_fn = 0

    exact_matches = 0
    neutral_posts = 0
    neutral_false_positives = 0

    errors = []

    for i, record in enumerate(records):
        expected = set(record["expected_narratives"])
        predicted = predictions[i]

        if predicted == expected:
            exact_matches += 1

        if not expected:
            neutral_posts += 1

            if predicted:
                neutral_false_positives += 1

        for category in categories:
            actual_positive = category in expected
            predicted_positive = category in predicted

            if actual_positive and predicted_positive:
                tp, fp, fn = 1, 0, 0
            elif not actual_positive and predicted_positive:
                tp, fp, fn = 0, 1, 0
            elif actual_positive and not predicted_positive:
                tp, fp, fn = 0, 0, 1
            else:
                tp, fp, fn = 0, 0, 0

            values = category_metrics.setdefault(
                category,
                {"tp": 0, "fp": 0, "fn": 0}
            )

            values["tp"] += tp
            values["fp"] += fp
            values["fn"] += fn

            total_tp += tp
            total_fp += fp
            total_fn += fn

        if predicted != expected:
            errors.append({
                "id": record["id"],
                "text": record["text"],
                "expected": sorted(expected),
                "predicted": sorted(predicted),
                "test_type": record["test_type"]
            })

    per_category_f1 = []

    for category, values in category_metrics.items():
        precision, recall, f1 = calculate_metrics(
            values["tp"],
            values["fp"],
            values["fn"]
        )

        values["precision"] = precision
        values["recall"] = recall
        values["f1"] = f1

        per_category_f1.append(f1)

    micro_precision, micro_recall, micro_f1 = calculate_metrics(
        total_tp,
        total_fp,
        total_fn
    )

    macro_f1 = (
        sum(per_category_f1) / len(per_category_f1)
        if per_category_f1 else 0.0
    )

    neutral_fp_rate = (
        neutral_false_positives / neutral_posts
        if neutral_posts else 0.0
    )

    return {
        "threshold": threshold,
        "category_metrics": category_metrics,
        "micro_precision": micro_precision,
        "micro_recall": micro_recall,
        "micro_f1": micro_f1,
        "macro_f1": macro_f1,
        "exact_matches": exact_matches,
        "exact_match_rate": exact_matches / len(records),
        "neutral_posts": neutral_posts,
        "neutral_false_positives": neutral_false_positives,
        "neutral_fp_rate": neutral_fp_rate,
        "errors": errors
    }


def evaluate_threshold(records, categories, scores, threshold):
    predictions = [
        get_semantic_predictions(categories, scores, i, threshold)
        for i in range(len(records))
    ]

    return evaluate_predictions(
        records, categories, predictions, threshold
    )


def evaluate_hybrid_threshold(records, categories, scores, threshold):
    predictions = []
    details = []

    for i, record in enumerate(records):
        predicted, detail = get_hybrid_predictions(
            record, categories, scores, i, threshold
        )

        predictions.append(predicted)
        details.append(detail)

    result = evaluate_predictions(
        records, categories, predictions, threshold
    )

    result["classification_details"] = details

    return result


def print_summary(label, result, total_records):
    print(f"\n{label}")
    print("-" * 65)

    print(
        f"Micro P/R/F1: "
        f"{result['micro_precision']:.4f} / "
        f"{result['micro_recall']:.4f} / "
        f"{result['micro_f1']:.4f}"
    )

    print(f"Macro F1: {result['macro_f1']:.4f}")

    print(
        f"Exact match: {result['exact_matches']}/"
        f"{total_records} "
        f"({result['exact_match_rate']:.4f})"
    )

    print(
        f"Neutral false positives: "
        f"{result['neutral_false_positives']}/"
        f"{result['neutral_posts']}"
    )

    print(
        f"Neutral false-positive rate: "
        f"{result['neutral_fp_rate']:.4f}"
    )


def print_per_category_results(result):
    for category, values in result["category_metrics"].items():
        print(f"\n{category}")
        print(
            f"TP={values['tp']} "
            f"FP={values['fp']} "
            f"FN={values['fn']}"
        )
        print(f"Precision: {values['precision']:.4f}")
        print(f"Recall: {values['recall']:.4f}")
        print(f"F1: {values['f1']:.4f}")


def compare_errors(semantic_result, hybrid_result):
    semantic_errors = {
        error["id"]: error
        for error in semantic_result["errors"]
    }

    hybrid_errors = {
        error["id"]: error
        for error in hybrid_result["errors"]
    }

    corrected = sorted(
        set(semantic_errors) - set(hybrid_errors)
    )

    newly_introduced = sorted(
        set(hybrid_errors) - set(semantic_errors)
    )

    remaining = sorted(
        set(semantic_errors) & set(hybrid_errors)
    )

    print("\nERROR COMPARISON: SEMANTIC VS HYBRID")
    print("=" * 70)

    print(f"Semantic-only errors: {len(semantic_errors)}")
    print(f"Hybrid errors: {len(hybrid_errors)}")
    print(f"Errors corrected by hybrid: {len(corrected)}")
    print(f"New errors introduced by hybrid: {len(newly_introduced)}")
    print(f"Errors remaining in both: {len(remaining)}")

    print("\nCORRECTED RECORDS")

    for record_id in corrected:
        error = semantic_errors[record_id]
        print(f"\n{record_id} | {error['test_type']}")
        print(f"Text: {error['text']}")
        print(f"Expected: {error['expected']}")
        print(f"Semantic prediction: {error['predicted']}")

    print("\nNEW ERRORS INTRODUCED")

    for record_id in newly_introduced:
        error = hybrid_errors[record_id]
        print(f"\n{record_id} | {error['test_type']}")
        print(f"Text: {error['text']}")
        print(f"Expected: {error['expected']}")
        print(f"Hybrid prediction: {error['predicted']}")

    return {
        "corrected": corrected,
        "new_errors": newly_introduced,
        "remaining": remaining
    }


def evaluate_organisation_attribution(records):
    tp = fp = fn = tn = 0
    errors = []

    for record in records:
        expected = record["organisation_mentioned"]
        predicted = bool(ENTITY_PATTERN.search(record["text"]))

        if expected and predicted:
            tp += 1
        elif not expected and predicted:
            fp += 1
        elif expected and not predicted:
            fn += 1
        else:
            tn += 1

        if expected != predicted:
            errors.append(record["id"])

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0

    accuracy = (
        (tp + tn) / (tp + fp + fn + tn)
        if (tp + fp + fn + tn) else 0.0
    )

    print("\nORGANISATION NAME / ALIAS MATCHING")
    print("-" * 70)
    print(f"TP: {tp}")
    print(f"FP: {fp}")
    print(f"FN: {fn}")
    print(f"TN: {tn}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall: {recall:.4f}")
    print(f"Accuracy: {accuracy:.4f}")
    print(f"Incorrect attribution records: {errors}")

    print(
        "\nNote: This tests explicit Acme Bank / ABK name matching only. "
        "It does not perform contextual entity resolution."
    )


def main():
    print("\nSOCIALWATCH - SEMANTIC VS HYBRID NARRATIVE EVALUATION")
    print("=" * 75)

    records = load_challenge_dataset()

    print(f"Challenge records loaded: {len(records)}")

    test_types = {}

    for record in records:
        test_types[record["test_type"]] = (
            test_types.get(record["test_type"], 0) + 1
        )

    print("\nTEST CASE DISTRIBUTION")

    for test_type, count in sorted(test_types.items()):
        print(f"{test_type}: {count}")

    categories, scores = score_challenge_posts(records)

    results_by_threshold = []

    print("\nSIDE-BY-SIDE THRESHOLD COMPARISON")
    print("=" * 75)

    for threshold in THRESHOLDS:
        semantic_result = evaluate_threshold(
            records, categories, scores, threshold
        )

        hybrid_result = evaluate_hybrid_threshold(
            records, categories, scores, threshold
        )

        results_by_threshold.append({
            "threshold": threshold,
            "semantic": semantic_result,
            "hybrid": hybrid_result
        })

        print(f"\nTHRESHOLD: {threshold:.2f}")

        print(
            f"Semantic-only | "
            f"Micro F1: {semantic_result['micro_f1']:.4f} | "
            f"Macro F1: {semantic_result['macro_f1']:.4f} | "
            f"Exact match: {semantic_result['exact_match_rate']:.4f} | "
            f"Neutral FP: {semantic_result['neutral_fp_rate']:.4f}"
        )

        print(
            f"Hybrid        | "
            f"Micro F1: {hybrid_result['micro_f1']:.4f} | "
            f"Macro F1: {hybrid_result['macro_f1']:.4f} | "
            f"Exact match: {hybrid_result['exact_match_rate']:.4f} | "
            f"Neutral FP: {hybrid_result['neutral_fp_rate']:.4f}"
        )

    # Compare both approaches at the same reference threshold.
    reference_threshold = 0.50

    reference = next(
        item for item in results_by_threshold
        if item["threshold"] == reference_threshold
    )

    semantic_reference = reference["semantic"]
    hybrid_reference = reference["hybrid"]

    print("\nREFERENCE THRESHOLD RESULTS")
    print("=" * 75)

    print_summary(
        "SEMANTIC-ONLY AT 0.50",
        semantic_reference,
        len(records)
    )

    print_summary(
        "HYBRID AT 0.50",
        hybrid_reference,
        len(records)
    )

    print("\nHYBRID PER-CATEGORY RESULTS AT 0.50")
    print("=" * 70)
    print_per_category_results(hybrid_reference)

    compare_errors(semantic_reference, hybrid_reference)

    # Show the strongest exploratory threshold for each approach.
    best_semantic = max(
        results_by_threshold,
        key=lambda item: item["semantic"]["macro_f1"]
    )

    best_hybrid = max(
        results_by_threshold,
        key=lambda item: item["hybrid"]["macro_f1"]
    )

    print("\nBEST EXPLORATORY RESULTS")
    print("=" * 70)

    print(
        f"Semantic-only: threshold={best_semantic['threshold']:.2f}, "
        f"macro F1={best_semantic['semantic']['macro_f1']:.4f}"
    )

    print(
        f"Hybrid: threshold={best_hybrid['threshold']:.2f}, "
        f"macro F1={best_hybrid['hybrid']['macro_f1']:.4f}"
    )

    print(
        "\nThe best thresholds are exploratory. "
        "Compare approaches at the same threshold before drawing conclusions."
    )

    evaluate_organisation_attribution(records)

    print("\nEVALUATION COMPLETE")
    print("Challenge dataset is separate from production data.")
    print("No production detection settings have been changed.")
    print("Results are specific to this manually curated challenge dataset.")


if __name__ == "__main__":
    main()
