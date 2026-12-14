
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from processing.hybrid_search import (
    keyword_search,
    regex_search,
    fuzzy_search,
    run_hybrid_search,
)


def check(name, condition):
    status = "PASS" if condition else "FAIL"
    print(f"{status}: {name}")
    return condition


def main():
    results = []

    print("\nSOCIALWATCH - SEARCH EDGE CASE TESTS")
    print("=" * 50)

    # 1. Case-insensitive keyword matching
    result = keyword_search(
        "ACME BANK reports a PAYMENT OUTAGE",
        ["Acme Bank", "payment outage"]
    )
    results.append(check(
        "Case-insensitive keyword matching",
        result["matched"] and len(result["evidence"]) == 2
    ))

    # 2. Empty text
    result = keyword_search("", ["Acme Bank"])
    results.append(check(
        "Empty text handled safely",
        not result["matched"]
    ))

    # 3. Null text
    result = keyword_search(None, ["Acme Bank"])
    results.append(check(
        "Null text handled safely",
        not result["matched"]
    ))

    # 4. Fuzzy matching with a typo
    result = fuzzy_search(
        "Acme Bnak reports mobile banking outage",
        ["Acme Bank"]
    )
    results.append(check(
        "Fuzzy matching detects entity typo",
        result["matched"]
    ))

    # 5. Invalid regex
    invalid_regex_handled = False

    try:
        regex_search("test message", ["("])
    except ValueError:
        invalid_regex_handled = True

    results.append(check(
        "Invalid regex raises ValueError",
        invalid_regex_handled
    ))

    # 6. Regex longer than 250 characters
    result = regex_search(
        "Acme Bank outage",
        ["A" * 251]
    )
    results.append(check(
        "Regex longer than 250 characters is skipped",
        not result["matched"]
    ))

    # 7. Case-insensitive regex
    result = regex_search(
        "ACME BANK PAYMENT OUTAGE",
        [r"payment outage"]
    )
    results.append(check(
        "Case-insensitive regex matching",
        result["matched"]
    ))

    # 8. Hybrid search without semantic matching
    hybrid_posts = [
        {
            "post_id": 1,
            "text": "Acme Bank reports mobile banking payment outage"
        },
        {
            "post_id": 2,
            "text": "Acme Bank announces a new branch opening"
        },
        {
            "post_id": 3,
            "text": "Other Bank reports mobile banking payment outage"
        }
    ]

    hybrid_results = run_hybrid_search(
        posts=hybrid_posts,
        query="mobile banking payment outage",
        entity="Acme Bank",
        keywords=["mobile banking", "payment outage"],
        regex_patterns=[],
        semantic_enabled=False
    )

    topic_matches = [
        post for post in hybrid_results
        if post["relevance_status"] == "ENTITY_AND_TOPIC_MATCH"
    ]

    entity_only = [
        post for post in hybrid_results
        if post["relevance_status"] == "ENTITY_ONLY"
    ]

    results.append(check(
        "Hybrid search works with semantic disabled",
        len(hybrid_results) == 2
        and len(topic_matches) == 1
        and len(entity_only) == 1
    ))

    # Summary
    passed = sum(results)
    failed = len(results) - passed

    print("\n" + "=" * 50)
    print(f"Total: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed:
        print("\nSome edge cases need investigation.")
    else:
        print("\nAll search edge-case tests passed.")


if __name__ == "__main__":
    main()
