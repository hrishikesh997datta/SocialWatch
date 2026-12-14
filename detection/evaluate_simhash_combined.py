
from detection.compare_simhash_features import TEST_PAIRS
from processing.simhash_engine import compare_texts


# Existing 23 manually labelled development pairs.
combined_pairs = []

for language, label, text_a, text_b in TEST_PAIRS:
    combined_pairs.append({
        "category": "Existing dataset",
        "label": int(label),
        "text_a": text_a,
        "text_b": text_b
    })


# Seven controlled test cases.
# Label 1 = lexical near-duplicate.
# Label 0 = unrelated pair.
CONTROLLED_PAIRS = [
    {
        "category": "Minor wording change",
        "label": 1,
        "text_a": "Acme Bank mobile banking services are reportedly unavailable.",
        "text_b": "Acme Bank's mobile banking services are reportedly unavailable."
    },
    {
        "category": "Added words and reordering",
        "label": 1,
        "text_a": "Customers should withdraw deposits from Acme Bank immediately.",
        "text_b": "Customers should immediately withdraw their deposits from Acme Bank."
    },
    {
        "category": "Punctuation change",
        "label": 1,
        "text_a": "Acme Bank is running out of money!",
        "text_b": "Acme Bank is running out of money."
    },
    {
        "category": "Word replacement",
        "label": 1,
        "text_a": "Acme Bank customers are reporting login problems.",
        "text_b": "Acme Bank customers are reporting access problems."
    },
    {
        "category": "Hashtag addition",
        "label": 1,
        "text_a": "Acme Bank customers are facing service disruption.",
        "text_b": "Acme Bank customers are facing service disruption. #AcmeBank"
    },
    {
        "category": "Unrelated messages",
        "label": 0,
        "text_a": "Acme Bank customers are reporting login problems.",
        "text_b": "The weather is sunny in Mumbai today."
    },
    {
        "category": "Contradictory wording",
        "label": 1,
        "text_a": "Acme Bank mobile banking services are unavailable.",
        "text_b": "Acme Bank mobile banking services are available."
    }
]

combined_pairs.extend(CONTROLLED_PAIRS)


def calculate_metrics(results, threshold):
    tp = fp = fn = tn = 0

    for item in results:
        actual = item["label"]
        predicted = item["distance"] <= threshold

        if actual == 1 and predicted:
            tp += 1
        elif actual == 0 and predicted:
            fp += 1
        elif actual == 1 and not predicted:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    return tp, fp, fn, tn, precision, recall, f1


def main():
    results = []

    for item in combined_pairs:
        comparison = compare_texts(
            item["text_a"],
            item["text_b"]
        )

        results.append({
            **item,
            "distance": comparison["hamming_distance"],
            "similarity": comparison["similarity"]
        })

    total = len(results)
    positives = sum(item["label"] == 1 for item in results)
    negatives = total - positives

    print("=" * 85)
    print("SOCIALWATCH - COMBINED SIMHASH EVALUATION")
    print("=" * 85)

    print(f"Existing labelled pairs: {len(TEST_PAIRS)}")
    print(f"Controlled test pairs: {len(CONTROLLED_PAIRS)}")
    print(f"Total evaluated pairs: {total}")
    print(f"Positive pairs: {positives}")
    print(f"Negative pairs: {negatives}")

    print("\nTHRESHOLD PERFORMANCE")
    print("-" * 85)
    print(
        f"{'Threshold':<12}{'TP':<7}{'FP':<7}{'FN':<7}"
        f"{'TN':<7}{'Precision':<12}{'Recall':<12}{'F1':<10}"
    )

    thresholds = [6, 10, 12, 16, 20, 24]

    for threshold in thresholds:
        tp, fp, fn, tn, precision, recall, f1 = (
            calculate_metrics(results, threshold)
        )

        print(
            f"{threshold:<12}{tp:<7}{fp:<7}{fn:<7}{tn:<7}"
            f"{precision:<12.4f}{recall:<12.4f}{f1:<10.4f}"
        )

    print("\nCONTROLLED TEST CASE RESULTS")
    print("-" * 85)

    for item in results:
        if item["category"] == "Existing dataset":
            continue

        print(
            f"{item['category']:<30}"
            f"Distance: {item['distance']:<4}"
            f"Label: {item['label']}"
        )

    print("\nCONTRADICTION CHECK")
    print("-" * 85)

    for item in results:
        if item["category"] == "Contradictory wording":
            print(f"Hamming distance: {item['distance']}")
            print(f"Text A: {item['text_a']}")
            print(f"Text B: {item['text_b']}")
            print(
                "Note: Lexical similarity does not establish "
                "agreement in meaning."
            )

    print("\n" + "=" * 85)
    print("EVALUATION COMPLETED")
    print("=" * 85)


if __name__ == "__main__":
    main()
