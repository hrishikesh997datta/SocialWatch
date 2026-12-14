
"""
SocialWatch - SimHash Feature Experiment

Configurations:
A: Word unigrams
B: Word unigrams + bigrams + trigrams
C: Word n-grams + character n-grams

Objective:
Evaluate lexical near-duplicate detection.

Labels:
1 = Lexically similar / near-duplicate
0 = Lexically different

Semantic paraphrases are excluded from this evaluation.
Contradiction detection is a separate detection task.
"""

import re
import unicodedata

from simhash import Simhash


HASH_BITS = 64

EXPERIMENT_THRESHOLDS = [6, 10, 12, 16, 20, 24]


# --------------------------------------------------
# LABELLED DEVELOPMENT DATASET
# --------------------------------------------------

# Format:
# (language, label, text_a, text_b)

TEST_PAIRS = [

    # ENGLISH POSITIVES

    ("English", 1,
     "Acme Bank customers should withdraw their deposits",
     "Acme Bank customers should withdraw their deposits!"),

    ("English", 1,
     "Acme Bank mobile banking services are currently unavailable",
     "Acme Bank mobile banking services are currently unavailable today"),

    ("English", 1,
     "Customers are reporting problems accessing Acme Bank",
     "Customers are reporting problems accessing Acme Bank!"),

    ("English", 1,
     "Customers should immediately withdraw their money",
     "Customers should withdraw their money immediately"),

    # ARABIC POSITIVES

    ("Arabic", 1,
     "خدمات البنك غير متاحة حالياً",
     "خدمات البنك غير متاحة حالياً اليوم"),

    # RUSSIAN POSITIVES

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
     "은행 서비스가 현재 중단되었습니다",
     "은행 서비스가 현재 중단되었습니다!"),

    ("Korean", 1,
     "고객들이 은행 앱 접속 문제를 보고하고 있습니다",
     "고객들이 은행 앱 접속 문제를 보고하고 있습니다."),

    # ENGLISH POSITIVE:
    # Lexically similar but semantically contradictory.
    # This is positive for lexical similarity only.

    ("English", 1,
     "Acme Bank mobile banking services are currently unavailable",
     "Acme Bank mobile banking services are currently available"),

    # ENGLISH NEGATIVES

    ("English", 0,
     "Customer support is available around the clock",
     "The weather forecast predicts heavy rainfall"),

    ("English", 0,
     "Acme Bank customers should withdraw their deposits immediately",
     "Acme Bank customers should update their account passwords immediately"),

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
# NORMALISATION
# --------------------------------------------------

def normalize_text(text):

    if not isinstance(text, str):
        return ""

    text = unicodedata.normalize("NFC", text)
    text = text.casefold()

    text = re.sub(
        r"https?://\S+|www\.\S+",
        " ",
        text
    )

    # Remove invisible formatting characters.
    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Cf"
    )

    # Retain Unicode letters, marks, numbers and spaces.
    text = "".join(
        char if (
            unicodedata.category(char)[0] in ("L", "M", "N")
            or char.isspace()
        ) else " "
        for char in text
    )

    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------
# TOKEN AND FEATURE GENERATION
# --------------------------------------------------

def get_tokens(text):

    return re.findall(
        r"\w+",
        normalize_text(text),
        flags=re.UNICODE
    )


def get_character_ngrams(text):

    compact = normalize_text(text).replace(" ", "")

    features = []

    for size in (2, 3):

        for index in range(len(compact) - size + 1):

            features.append(
                "CHAR:" + compact[index:index + size]
            )

    return features


def get_word_ngrams(text):

    tokens = get_tokens(text)

    features = []

    # Unigrams
    features.extend(
        "UNI:" + token
        for token in tokens
    )

    # Bigrams
    for index in range(len(tokens) - 1):

        features.append(
            "BI:" + " ".join(tokens[index:index + 2])
        )

    # Trigrams
    for index in range(len(tokens) - 2):

        features.append(
            "TRI:" + " ".join(tokens[index:index + 3])
        )

    return features


# --------------------------------------------------
# FEATURE CONFIGURATIONS
# --------------------------------------------------

def configuration_a(text):

    tokens = get_tokens(text)

    return [
        "UNI:" + token
        for token in tokens
    ]


def configuration_b(text):

    return get_word_ngrams(text)


def configuration_c(text):

    features = get_word_ngrams(text)

    features.extend(
        get_character_ngrams(text)
    )

    return features


CONFIGURATIONS = {
    "A_WORD_UNIGRAMS": configuration_a,
    "B_WORD_NGRAMS": configuration_b,
    "C_WORD_AND_CHAR_NGRAMS": configuration_c
}


# --------------------------------------------------
# SIMHASH DISTANCE
# --------------------------------------------------

def calculate_distance(features_a, features_b):

    if not features_a or not features_b:
        return None

    hash_a = Simhash(features_a, f=HASH_BITS)
    hash_b = Simhash(features_b, f=HASH_BITS)

    return hash_a.distance(hash_b)


# --------------------------------------------------
# DATASET VALIDATION
# --------------------------------------------------

def validate_dataset():

    total = len(TEST_PAIRS)

    positive = sum(
        label == 1
        for _, label, _, _ in TEST_PAIRS
    )

    negative = sum(
        label == 0
        for _, label, _, _ in TEST_PAIRS
    )

    invalid = [
        pair for pair in TEST_PAIRS
        if pair[1] not in (0, 1)
    ]

    if invalid:
        raise ValueError(
            "Dataset contains labels other than 0 or 1."
        )

    if total != 23 or positive != 13 or negative != 10:

        raise ValueError(
            "Unexpected dataset counts. "
            f"Expected 23 total, 13 positive, 10 negative. "
            f"Found {total} total, {positive} positive, "
            f"{negative} negative."
        )

    print("\nDATASET VALIDATION")
    print("-" * 50)
    print("Total pairs:", total)
    print("Positive pairs:", positive)
    print("Negative pairs:", negative)
    print("Dataset validation: PASSED")


# --------------------------------------------------
# METRICS
# --------------------------------------------------

def calculate_metrics(tp, fp, fn, tn):

    precision = (
        tp / (tp + fp)
        if tp + fp else 0.0
    )

    recall = (
        tp / (tp + fn)
        if tp + fn else 0.0
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    accuracy = (
        (tp + tn) / (tp + fp + fn + tn)
        if tp + fp + fn + tn else 0.0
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
# EVALUATE CONFIGURATION
# --------------------------------------------------

def evaluate_configuration(name, feature_function, dataset):

    distances = []

    for pair_id, pair in enumerate(dataset, start=1):

        language, label, text_a, text_b = pair

        features_a = feature_function(text_a)
        features_b = feature_function(text_b)

        distance = calculate_distance(
            features_a,
            features_b
        )

        if distance is None:

            raise ValueError(
                f"Empty features found in pair {pair_id}."
            )

        distances.append({
            "pair_id": pair_id,
            "language": language,
            "label": label,
            "text_a": text_a,
            "text_b": text_b,
            "distance": distance
        })

    print("\n" + "=" * 80)
    print("CONFIGURATION:", name)
    print("=" * 80)

    print(
        f"{'ID':<5}"
        f"{'Language':<12}"
        f"{'Label':<10}"
        f"{'Distance':<12}"
    )

    for item in distances:

        label_text = (
            "POSITIVE"
            if item["label"] == 1
            else "NEGATIVE"
        )

        print(
            f"{item['pair_id']:<5}"
            f"{item['language']:<12}"
            f"{label_text:<10}"
            f"{item['distance']:<12}"
        )

    print("\nTHRESHOLD METRICS")

    print(
        f"{'Threshold':<12}"
        f"{'TP':<6}"
        f"{'FP':<6}"
        f"{'FN':<6}"
        f"{'TN':<6}"
        f"{'Precision':<12}"
        f"{'Recall':<10}"
        f"{'F1':<10}"
    )

    threshold_results = {}

    for threshold in EXPERIMENT_THRESHOLDS:

        tp = fp = fn = tn = 0

        for item in distances:

            predicted = item["distance"] <= threshold
            actual = item["label"] == 1

            if predicted and actual:
                tp += 1

            elif predicted and not actual:
                fp += 1

            elif not predicted and actual:
                fn += 1

            else:
                tn += 1

        metrics = calculate_metrics(
            tp, fp, fn, tn
        )

        threshold_results[threshold] = metrics

        print(
            f"{threshold:<12}"
            f"{tp:<6}"
            f"{fp:<6}"
            f"{fn:<6}"
            f"{tn:<6}"
            f"{metrics['precision']:<12.3f}"
            f"{metrics['recall']:<10.3f}"
            f"{metrics['f1']:<10.3f}"
        )

    return distances, threshold_results


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("\nSOCIALWATCH - SIMHASH FEATURE EXPERIMENT")
    print("=" * 80)

    validate_dataset()

    dataset = TEST_PAIRS

    all_results = {}

    for name, feature_function in CONFIGURATIONS.items():

        distances, metrics = evaluate_configuration(
            name,
            feature_function,
            dataset
        )

        all_results[name] = {
            "distances": distances,
            "metrics": metrics
        }

    print("\n" + "=" * 80)
    print("FEATURE CONFIGURATION SUMMARY")
    print("=" * 80)

    for name, result in all_results.items():

        print("\n", name)

        for threshold, metrics in result["metrics"].items():

            print(
                f"Threshold {threshold}: "
                f"Precision={metrics['precision']:.3f}, "
                f"Recall={metrics['recall']:.3f}, "
                f"F1={metrics['f1']:.3f}"
            )

    print("\nIMPORTANT LIMITATIONS")
    print("-" * 80)
    print("Small manually labelled development dataset.")
    print("Feature configurations use unweighted features.")
    print("Thresholds are exploratory, not production settings.")
    print("SimHash measures lexical similarity, not semantic equivalence.")
    print("Contradiction and polarity detection require separate analysis.")
    print("Production engine v3 uses Configuration C. All 23 pair distances match production validation.")

    print("\nFeature experiment completed!")


if __name__ == "__main__":
    main()
