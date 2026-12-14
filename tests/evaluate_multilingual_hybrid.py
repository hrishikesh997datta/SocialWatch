
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from evaluate_multilingual_search import DATASET
from processing.hybrid_search import run_hybrid_search

QUERY = "Acme Bank"

ALIASES = ["AcmeBank", "Acme Financial"]

KEYWORDS = [
    "withdrawal",
    "mobile banking",
    "payment failure",
    "service outage",
    "account access"
]

REGEX_PATTERNS = [
    r"\bAcme Bank\b",
    r"\bAcmeBank\b",
    r"\bAcme Financial\b"
]


def metrics(actual, predicted):

    tp = sum(a == 1 and p == 1 for a, p in zip(actual, predicted))
    fp = sum(a == 0 and p == 1 for a, p in zip(actual, predicted))
    fn = sum(a == 1 and p == 0 for a, p in zip(actual, predicted))
    tn = sum(a == 0 and p == 0 for a, p in zip(actual, predicted))

    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0
    )

    return tp, fp, fn, tn, precision, recall, f1


def main():

    posts = []
    labels = {}
    languages = {}

    for language, records in DATASET.items():

        for post_id, text, label in records:

            post_id = str(post_id)

            posts.append({
                "post_id": post_id,
                "external_post_id": post_id,
                "platform": "telegram",
                "text": text
            })

            labels[post_id] = label
            languages[post_id] = language

    results = run_hybrid_search(
        posts=posts,
        query=QUERY,
        aliases=ALIASES,
        keywords=KEYWORDS,
        regex_patterns=REGEX_PATTERNS
    )

    returned_ids = {
        str(result["post_id"])
        for result in results
    }

    print("\nMULTILINGUAL HYBRID RESULTS")
    print("=" * 60)

    for language in DATASET:

        language_ids = [
            post_id
            for post_id, lang in languages.items()
            if lang == language
        ]

        actual = [labels[post_id] for post_id in language_ids]

        predicted = [
            int(post_id in returned_ids)
            for post_id in language_ids
        ]

        tp, fp, fn, tn, precision, recall, f1 = metrics(
            actual, predicted
        )

        print(f"\n{language}")
        print("-" * 35)
        print(f"TP: {tp} | FP: {fp} | FN: {fn} | TN: {tn}")
        print(f"Precision: {precision:.4f}")
        print(f"Recall: {recall:.4f}")
        print(f"F1: {f1:.4f}")

    actual_all = list(labels.values())

    predicted_all = [
        int(post_id in returned_ids)
        for post_id in labels
    ]

    tp, fp, fn, tn, precision, recall, f1 = metrics(
        actual_all, predicted_all
    )

    print("\nOVERALL")
    print("-" * 35)
    print(f"TP: {tp} | FP: {fp} | FN: {fn} | TN: {tn}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall: {recall:.4f}")
    print(f"F1: {f1:.4f}")

    print("\nMultilingual hybrid evaluation completed.")


if __name__ == "__main__":
    main()
