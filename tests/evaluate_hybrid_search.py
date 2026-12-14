
import sys
from pathlib import Path

# Add SocialWatch project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from processing.hybrid_search import (
    keyword_search,
    regex_search,
    fuzzy_search,
    semantic_search,
    run_hybrid_search,
    SEMANTIC_THRESHOLD,
)


QUERY = "Acme Bank"

ALIASES = ["AcmeBank", "Acme Financial"]

KEYWORDS = [
    "withdrawal",
    "mobile banking",
    "payment failure",
    "service outage",
    "account access",
]

REGEX_PATTERNS = [
    r"\bAcme Bank\b",
    r"\bAcmeBank\b",
    r"\bAcme Financial\b",
    r"\b(withdrawal|mobile banking|payment failure|service outage|account access)\b",
]


# Label: 1 = relevant, 0 = irrelevant
# All records are fictional test data.

POSTS = [
    (1, 1, "Acme Bank mobile banking users report login failures today."),
    (2, 1, "Customers report withdrawal failures at Acme Bank ATMs."),
    (3, 1, "AcmeBank payment services are reportedly unavailable."),
    (4, 1, "Acme Bank customers complain about delayed transactions."),
    (5, 1, "Acme Financial announces a mobile banking service outage."),
    (6, 1, "Users cannot access their Acme Bank accounts."),
    (7, 1, "Acme Bank customers report failed UPI payments."),
    (8, 1, "Several users mention withdrawal problems with AcmeBank."),
    (9, 1, "Acme Financial mobile application is not responding."),
    (10, 1, "Customers are discussing a possible Acme Bank service disruption."),
    (11, 1, "Acme Bank payment failure complaints are increasing."),
    (12, 1, "Users report problems accessing mobile banking services at AcmeBank."),
    (13, 1, "Acme Bank customers report transaction delays."),
    (14, 1, "A discussion mentions Acme Financial account access problems."),
    (15, 1, "People are reporting ATM withdrawal issues involving Acme Bank."),
    (16, 1, "AcmeBank users report that online payments are failing."),
    (17, 1, "Customers discuss an outage affecting Acme Bank digital services."),
    (18, 1, "Acme Financial users report login and authentication problems."),
    (19, 1, "A post discusses disruption in Acme Bank payment services."),
    (20, 1, "Users complain that AcmeBank mobile banking is unavailable."),

    (21, 0, "The river bank is crowded after heavy rainfall."),
    (22, 0, "A new mobile application has been released for photography."),
    (23, 0, "Users discuss international football match results."),
    (24, 0, "The bank of the river has become a popular tourist destination."),
    (25, 0, "A technology company announces a new cloud computing product."),
    (26, 0, "Customers discuss problems with a shopping application."),
    (27, 0, "The financial market reported a rise in technology stocks."),
    (28, 0, "A mobile banking application tutorial for beginners."),
    (29, 0, "Heavy rainfall caused flooding near the river bank."),
    (30, 0, "A discussion about payment technology in online shopping."),
    (31, 0, "Users report login problems with a social media platform."),
    (32, 0, "A company announces its quarterly financial results."),
    (33, 0, "The river bank is undergoing environmental restoration."),
    (34, 0, "A new smartphone model has improved mobile connectivity."),
    (35, 0, "Customers discuss delays in food delivery services."),
    (36, 0, "The stock market reacts to global economic developments."),
    (37, 0, "A public discussion about cybersecurity awareness."),
    (38, 0, "Users report problems with a video streaming service."),
    (39, 0, "A technology conference discusses artificial intelligence."),
    (40, 0, "The river bank is a popular location for morning walks."),
]


def calculate_metrics(actual, predicted):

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

    accuracy = (tp + tn) / len(actual) if actual else 0

    return {
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "Precision": precision,
        "Recall": recall,
        "F1": f1,
        "Accuracy": accuracy,
    }


def show_results(name, metrics):

    print(f"\n{name}")
    print("-" * 45)
    print(f"TP        : {metrics['TP']}")
    print(f"FP        : {metrics['FP']}")
    print(f"FN        : {metrics['FN']}")
    print(f"TN        : {metrics['TN']}")
    print(f"Precision : {metrics['Precision']:.4f}")
    print(f"Recall    : {metrics['Recall']:.4f}")
    print(f"F1 Score  : {metrics['F1']:.4f}")
    print(f"Accuracy  : {metrics['Accuracy']:.4f}")


def main():

    actual = [label for _, label, _ in POSTS]
    texts = [text for _, _, text in POSTS]

    print("=" * 55)
    print("SOCIALWATCH - HYBRID SEARCH EVALUATION")
    print("=" * 55)

    print(f"Query: {QUERY}")
    print(f"Total test posts: {len(POSTS)}")
    print(f"Relevant posts: {sum(actual)}")
    print(f"Irrelevant posts: {len(actual) - sum(actual)}")

    search_terms = [QUERY] + ALIASES + KEYWORDS

    # 1. KEYWORD SEARCH

    keyword_predictions = []

    for post in texts:
        result = keyword_search(post, search_terms)
        keyword_predictions.append(int(result["matched"]))

    show_results(
        "KEYWORD SEARCH",
        calculate_metrics(actual, keyword_predictions)
    )

    # 2. REGEX SEARCH

    regex_predictions = []

    for post in texts:
        result = regex_search(post, REGEX_PATTERNS)
        regex_predictions.append(int(result["matched"]))

    show_results(
        "REGEX SEARCH",
        calculate_metrics(actual, regex_predictions)
    )

    # 3. FUZZY SEARCH

    fuzzy_predictions = []

    for post in texts:
        result = fuzzy_search(post, search_terms)
        fuzzy_predictions.append(int(result["matched"]))

    show_results(
        "FUZZY SEARCH",
        calculate_metrics(actual, fuzzy_predictions)
    )

    # 4. SEMANTIC SEARCH
    # semantic_search expects post dictionaries, not plain strings.

    print("\nLoading semantic model...")
    print("First run may download the model if it is not cached.")

    semantic_posts = [
        {"text": text}
        for text in texts
    ]

    semantic_scores = semantic_search(QUERY, semantic_posts)

    semantic_predictions = [
        int(float(score) >= SEMANTIC_THRESHOLD)
        for score in semantic_scores
    ]

    show_results(
        "SEMANTIC SEARCH",
        calculate_metrics(actual, semantic_predictions)
    )

    # 5. HYBRID SEARCH

    print("\nRunning hybrid search...")

    hybrid_posts = [
        {
            "post_id": str(post_id),
            "platform": "telegram",
            "external_post_id": str(post_id),
            "text": text,
        }
        for post_id, _, text in POSTS
    ]

    search_results = run_hybrid_search(
            posts=hybrid_posts,
            query=QUERY,
            entity=QUERY,
            aliases=ALIASES,
            keywords=KEYWORDS,
            regex_patterns=REGEX_PATTERNS,
    )

    # Identify which synthetic posts were returned.
    hybrid_ids = {
        str(result.get("external_post_id", result.get("post_id")))
        for result in search_results
    }

    hybrid_predictions = [
        int(str(post_id) in hybrid_ids)
        for post_id, _, _ in POSTS
    ]

    show_results(
        "HYBRID SEARCH",
        calculate_metrics(actual, hybrid_predictions)
    )

    # 6. HYBRID SEARCH ERROR ANALYSIS

    print("\n" + "=" * 55)
    print("HYBRID SEARCH ERROR ANALYSIS")
    print("=" * 55)

    false_positive_count = 0
    false_negative_count = 0

    for post_id, label, text in POSTS:

        predicted = int(str(post_id) in hybrid_ids)

        if label == 0 and predicted == 1:
            false_positive_count += 1
            print(f"\nFALSE POSITIVE | Post {post_id}")
            print(text)

        elif label == 1 and predicted == 0:
            false_negative_count += 1
            print(f"\nFALSE NEGATIVE | Post {post_id}")
            print(text)

    print("\nError summary:")
    print(f"False positives: {false_positive_count}")
    print(f"False negatives: {false_negative_count}")

    print("\n" + "=" * 55)
    print("EVALUATION COMPLETED")
    print("=" * 55)


if __name__ == "__main__":
    main()
