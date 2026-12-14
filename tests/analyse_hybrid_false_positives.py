
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from processing.hybrid_search import (
    keyword_search,
    regex_search,
    fuzzy_search,
    semantic_search,
    calculate_hybrid_score,
    METHOD_WEIGHTS,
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

SEARCH_TERMS = [QUERY] + ALIASES + KEYWORDS

REGEX_PATTERNS = [
    r"\bAcme Bank\b",
    r"\bAcmeBank\b",
    r"\bAcme Financial\b",
    r"\b(withdrawal|mobile banking|payment failure|service outage|account access)\b",
]

FALSE_POSITIVES = [
    {
        "id": 27,
        "text": "The financial market reported a rise in technology stocks."
    },
    {
        "id": 28,
        "text": "A mobile banking application tutorial for beginners."
    },
]


def print_section(title):
    print("\n" + "=" * 65)
    print(title)
    print("=" * 65)


def main():

    print_section("SOCIALWATCH - HYBRID FALSE POSITIVE ANALYSIS")

    texts = [post["text"] for post in FALSE_POSITIVES]

    print("\nLoading semantic model and calculating scores...")

    semantic_posts = [{"text": text} for text in texts]
    semantic_scores = semantic_search(QUERY, semantic_posts)

    for index, post in enumerate(FALSE_POSITIVES):

        text = post["text"]

        print_section(f"POST {post['id']}")
        print("Text:", text)

        # 1. Keyword search
        keyword_result = keyword_search(text, SEARCH_TERMS)

        print("\n1. KEYWORD SEARCH")
        print("Matched:", keyword_result.get("matched"))
        print("Score:", keyword_result.get("score"))
        print("Evidence:", keyword_result.get("evidence"))

        # 2. Regex search
        regex_result = regex_search(text, REGEX_PATTERNS)

        print("\n2. REGEX SEARCH")
        print("Matched:", regex_result.get("matched"))
        print("Score:", regex_result.get("score"))
        print("Evidence:", regex_result.get("evidence"))

        # 3. Fuzzy search
        fuzzy_result = fuzzy_search(text, SEARCH_TERMS)

        print("\n3. FUZZY SEARCH")
        print("Matched:", fuzzy_result.get("matched"))
        print("Score:", fuzzy_result.get("score"))
        print("Evidence:", fuzzy_result.get("evidence"))

        # 4. Semantic search
        semantic_score = float(semantic_scores[index])
        semantic_matched = semantic_score >= SEMANTIC_THRESHOLD

        print("\n4. SEMANTIC SEARCH")
        print("Score:", round(semantic_score, 4))
        print("Threshold:", SEMANTIC_THRESHOLD)
        print("Matched:", semantic_matched)

        # 5. Hybrid score
        # Pass the five arguments expected by calculate_hybrid_score().
        hybrid_result = calculate_hybrid_score(
            keyword_result,
            regex_result,
            fuzzy_result,
            semantic_score,
            semantic_matched
        )

        print("\n5. HYBRID SCORE")
        print("Result:", hybrid_result)

        # 6. Contributing methods
        print("\n6. CONTRIBUTING METHODS")

        method_results = {
            "keyword": keyword_result,
            "regex": regex_result,
            "fuzzy": fuzzy_result,
            "semantic": {
                "matched": semantic_matched,
                "score": semantic_score,
                "evidence": []
            }
        }

        for method, result in method_results.items():

            if result.get("matched"):
                print(
                    f"- {method}: "
                    f"score={result.get('score')}, "
                    f"weight={METHOD_WEIGHTS.get(method)}"
                )

        if not any(
            result.get("matched")
            for result in method_results.values()
        ):
            print("No methods contributed to this result.")

    print_section("DIAGNOSTIC COMPLETED")


if __name__ == "__main__":
    main()
