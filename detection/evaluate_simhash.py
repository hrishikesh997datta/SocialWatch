
"""
SocialWatch - Detailed SimHash Evaluation

Features:
1. Overall threshold comparison.
2. Language-wise evaluation.
3. False-positive and false-negative inspection.
4. Evaluation at thresholds 6, 10 and 12.

Labels:
1 = Lexical near-duplicate
0 = Different message

This is a manually labelled development dataset,
not an independent production benchmark.
"""

from collections import defaultdict

from processing.simhash_engine import compare_texts


# --------------------------------------------------
# 1. LABELLED TEST DATASET
# --------------------------------------------------

# Format:
# (language, label, text_a, text_b)

TEST_PAIRS = [

    # ENGLISH POSITIVES
    ("English", 1,
     "Withdraw your money from Acme Bank immediately",
     "Withdraw your money from Acme Bank now"),

    ("English", 1,
     "Acme Bank customers should withdraw their deposits",
     "Acme Bank customers should withdraw their deposits!"),

    ("English", 1,
     "Acme Bank mobile banking services are currently unavailable",
     "Acme Bank mobile banking services are currently unavailable today"),

    ("English", 1,
     "Customers are reporting problems accessing Acme Bank",
     "Customers are reporting problems accessing Acme Bank!"),

    # ARABIC POSITIVES
    ("Arabic", 1,
     "اسحب أموالك من البنك فوراً",
     "اسحب أموالك من البنك الآن"),

    ("Arabic", 1,
     "خدمات البنك غير متاحة حالياً",
     "خدمات البنك غير متاحة حالياً اليوم"),

    # RUSSIAN POSITIVES
    ("Russian", 1,
     "Снимите деньги со счёта немедленно",
     "Снимите деньги со счёта сейчас"),

    ("Russian", 1,
     "Банковские услуги временно недоступны",
     "Банковские услуги временно недоступны сегодня"),

    ("Russian", 1,
     "Клиенты сообщают о проблемах с доступом к банку",
     "Клиенты сообщают о проблемах с доступом к банку!"),

    # CHINESE POSITIVES
    ("Chinese", 1,
     "立即从银行提取您的存款",
     "请立即从银行提取您的存款"),

    ("Chinese", 1,
     "银行服务目前无法使用",
     "银行服务目前无法使用了"),

    ("Chinese", 1,
     "客户正在报告银行应用程序访问问题",
     "客户正在报告银行应用程序访问问题！"),

    # KOREAN POSITIVES
    ("Korean", 1,
     "은행에서 즉시 돈을 인출하세요",
     "은행에서 지금 돈을 인출하세요"),

    ("Korean", 1,
     "은행 서비스가 현재 중단되었습니다",
     "은행 서비스가 현재 중단되었습니다!"),

    ("Korean", 1,
     "고객들이 은행 앱 접속 문제를 보고하고 있습니다",
     "고객들이 은행 앱 접속 문제를 보고하고 있습니다."),

    # ENGLISH NEGATIVES
    ("English", 0,
     "Customer support is available around the clock",
     "The weather forecast predicts heavy rainfall"),

    ("English", 0,
     "Acme Bank customers should withdraw their deposits immediately",
     "Acme Bank customers should update their account passwords immediately"),

    ("English", 0,
     "Acme Bank mobile banking services are currently unavailable",
     "Acme Bank mobile banking services are currently available"),

    ("English", 0,
     "Customers are reporting problems accessing Acme Bank",
     "Customers are reporting problems accessing the airport"),

    ("English", 0,
     "The bank announced a new savings account",
     "The bank announced a new aircraft maintenance facility"),

    ("English", 0,
     "Customer credentials were exposed online",
     "Customer support services were extended online"),

    ("English", 0,
     "Acme Bank announced a new mobile application",
     "Acme Bank announced a new branch opening"),

    # ARABIC NEGATIVE
    ("Arabic", 0,
     "اسحب أموالك من البنك فوراً",
     "قم بتحديث كلمة مرور حسابك البنكي فوراً"),

    # RUSSIAN NEGATIVE
    ("Russian", 0,
     "Банковские услуги временно недоступны",
     "Банковские услуги доступны круглосуточно"),

    # CHINESE NEGATIVE
    ("Chinese", 0,
     "银行服务目前无法使用",
     "银行服务目前可以正常使用"),

    # KOREAN NEGATIVE
    ("Korean", 0,
     "은행 서비스가 현재 중단되었습니다",
     "은행 서비스가 현재 정상적으로 운영되고 있습니다"),
]


# --------------------------------------------------
# 2. METRIC CALCULATION
# --------------------------------------------------

def calculate_metrics(tp, fp, fn, tn):

    precision = (
        tp / (tp + fp)
        if (tp + fp) else 0.0
    )

    recall = (
        tp / (tp + fn)
        if (tp + fn) else 0.0
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) else 0.0
    )

    accuracy = (
        (tp + tn) / (tp + fp + fn + tn)
        if (tp + fp + fn + tn) else 0.0
    )

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": accuracy
    }


# --------------------------------------------------
# 3. GENERATE SIMHASH DISTANCES
# --------------------------------------------------

def classify_pairs():

    evaluated = []

    for pair_id, pair in enumerate(TEST_PAIRS, start=1):

        language, label, text_a, text_b = pair

        comparison = compare_texts(text_a, text_b)

        distance = comparison["hamming_distance"]

        if distance is None:
            raise ValueError(
                f"Invalid fingerprint for pair {pair_id}"
            )

        evaluated.append({
            "pair_id": pair_id,
            "language": language,
            "label": label,
            "distance": distance,
            "text_a": text_a,
            "text_b": text_b
        })

    return evaluated


# --------------------------------------------------
# 4. CONFUSION MATRIX
# --------------------------------------------------

def calculate_confusion(pairs, threshold):

    tp = 0
    fp = 0
    fn = 0
    tn = 0

    errors = []

    for pair in pairs:

        predicted = pair["distance"] <= threshold
        actual = pair["label"] == 1

        if predicted and actual:
            tp += 1
            outcome = "TP"

        elif predicted and not actual:
            fp += 1
            outcome = "FP"

        elif not predicted and actual:
            fn += 1
            outcome = "FN"

        else:
            tn += 1
            outcome = "TN"

        if outcome in ("FP", "FN"):

            errors.append({
                **pair,
                "outcome": outcome
            })

    metrics = calculate_metrics(tp, fp, fn, tn)

    return metrics, errors


# --------------------------------------------------
# 5. PRINT CLASSIFICATION ERRORS
# --------------------------------------------------

def print_errors(errors):

    if not errors:
        print("No classification errors at this threshold.")
        return

    for error in errors:

        print("\n----------------------------------------")

        print(f"Pair ID: {error['pair_id']}")
        print(f"Language: {error['language']}")
        print(f"Outcome: {error['outcome']}")
        print(f"Hamming distance: {error['distance']}")

        print(f"Message A: {error['text_a']}")
        print(f"Message B: {error['text_b']}")


# --------------------------------------------------
# 6. OVERALL THRESHOLD EVALUATION
# --------------------------------------------------

def evaluate_thresholds(evaluated):

    thresholds = [6, 10, 12]

    print("\nOVERALL THRESHOLD COMPARISON")
    print("=" * 75)

    print(
        f"{'Threshold':<12}"
        f"{'TP':<6}{'FP':<6}{'FN':<6}{'TN':<6}"
        f"{'Precision':<12}{'Recall':<10}{'F1':<10}"
    )

    results = {}

    for threshold in thresholds:

        metrics, _ = calculate_confusion(
            evaluated,
            threshold
        )

        results[threshold] = metrics

        print(
            f"{threshold:<12}"
            f"{metrics['tp']:<6}"
            f"{metrics['fp']:<6}"
            f"{metrics['fn']:<6}"
            f"{metrics['tn']:<6}"
            f"{metrics['precision']:<12.3f}"
            f"{metrics['recall']:<10.3f}"
            f"{metrics['f1']:<10.3f}"
        )

    return results


# --------------------------------------------------
# 7. LANGUAGE-WISE EVALUATION
# --------------------------------------------------

def evaluate_languages(evaluated):

    language_groups = defaultdict(list)

    for pair in evaluated:
        language_groups[pair["language"]].append(pair)

    thresholds = [6, 12]

    print("\nLANGUAGE-WISE EVALUATION")
    print("=" * 75)

    for language in sorted(language_groups):

        language_pairs = language_groups[language]

        print(f"\nLANGUAGE: {language}")
        print(f"Total pairs: {len(language_pairs)}")

        for threshold in thresholds:

            metrics, _ = calculate_confusion(
                language_pairs,
                threshold
            )

            print(
                f"Threshold {threshold} | "
                f"TP={metrics['tp']} | "
                f"FP={metrics['fp']} | "
                f"FN={metrics['fn']} | "
                f"TN={metrics['tn']} | "
                f"Precision={metrics['precision']:.3f} | "
                f"Recall={metrics['recall']:.3f} | "
                f"F1={metrics['f1']:.3f}"
            )


# --------------------------------------------------
# 8. ERROR INSPECTION AT MULTIPLE THRESHOLDS
# --------------------------------------------------

def inspect_errors(evaluated):

    thresholds = [6, 12]

    for threshold in thresholds:

        _, errors = calculate_confusion(
            evaluated,
            threshold
        )

        print(
            f"\nERROR INSPECTION AT THRESHOLD {threshold}"
        )

        print("=" * 75)

        print_errors(errors)


# --------------------------------------------------
# 9. MAIN EVALUATION WORKFLOW
# --------------------------------------------------

def evaluate():

    print("\nSOCIALWATCH - DETAILED SIMHASH EVALUATION")
    print("=" * 75)

    evaluated = classify_pairs()

    positive_count = sum(
        pair["label"] == 1 for pair in evaluated
    )

    negative_count = sum(
        pair["label"] == 0 for pair in evaluated
    )

    print(f"Total pairs: {len(evaluated)}")
    print(f"Positive pairs: {positive_count}")
    print(f"Negative pairs: {negative_count}")

    # Overall threshold comparison.
    results = evaluate_thresholds(evaluated)

    # Language-wise performance.
    evaluate_languages(evaluated)

    # Inspect false positives and false negatives
    # at both the current and experimental thresholds.
    inspect_errors(evaluated)

    # Current engine threshold remains unchanged.
    current_threshold = 6

    current_metrics = results[current_threshold]

    print("\nCURRENT ENGINE THRESHOLD ANALYSIS")
    print("=" * 75)

    print(f"Threshold: {current_threshold}")
    print(f"Precision: {current_metrics['precision']:.4f}")
    print(f"Recall: {current_metrics['recall']:.4f}")
    print(f"F1-score: {current_metrics['f1']:.4f}")
    print(f"Accuracy: {current_metrics['accuracy']:.4f}")

    print("\nEVALUATION LIMITATIONS")
    print("=" * 75)

    print("The dataset is small and manually labelled.")
    print("Language-wise metrics are descriptive only.")
    print("This is not an independent holdout evaluation.")
    print("Thresholds are not automatically changed.")
    print(
        "SimHash measures lexical fingerprint similarity, "
        "not semantic equivalence or coordinated intent."
    )

    print("\nDetailed SimHash evaluation completed!")


# --------------------------------------------------
# 10. PROGRAM ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    evaluate()
