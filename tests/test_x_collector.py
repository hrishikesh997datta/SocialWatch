"""
SocialWatch - X Synthetic Collector Tests

Tests keyword-only, regex-only, and combined OR matching.
All records are generated locally by SocialWatch; no X API is used.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from collectors.base_collector import CollectionRequest
from collectors.x_collector import XCollector


TOPIC = "Acme Bank"
START_DATE = "2026-12-01"
END_DATE = "2026-12-11"


def run_case(name, keywords, regex_patterns):
    request = CollectionRequest(
        topic=TOPIC,
        keywords=keywords,
        regex_patterns=regex_patterns,
        start_date=START_DATE,
        end_date=END_DATE,
        platform="x",
    )

    result = XCollector(seed=42).collect(request)

    print(f"\n===== {name} =====")
    print("Status:", result.status)
    print(
        "Synthetic X posts available:",
        result.match_stats["synthetic_x_available"],
    )
    print("Posts examined:", result.match_stats["scanned"])
    print("Matching posts:", result.collected_count)
    print("Keyword-only:", result.match_stats["keyword_only"])
    print("Regex-only:", result.match_stats["regex_only"])
    print("Both:", result.match_stats["both_matches"])
    print("Errors:", result.errors)

    assert result.status == "completed", (
        f"{name}: expected completed status, got {result.status}"
    )
    assert result.match_stats["synthetic_x_available"] > 0, (
        f"{name}: no synthetic X posts were generated"
    )
    assert result.match_stats["scanned"] > 0, (
        f"{name}: no posts were examined"
    )
    assert not result.errors, f"{name}: unexpected errors: {result.errors}"

    for post in result.posts:
        assert post.platform == "x"
        assert post.source_type == "synthetic"
        assert post.external_post_id
        assert post.text.strip()

    return result


def main():
    # 1. Keyword-only: no regex patterns supplied.
    keyword_result = run_case(
        "KEYWORD-ONLY MATCHING",
        keywords=["financial crisis"],
        regex_patterns=[],
    )
    assert keyword_result.collected_count > 0
    assert keyword_result.match_stats["regex_only"] == 0
    assert keyword_result.match_stats["both_matches"] == 0

    # 2. Regex-only: no keywords supplied.
    regex_result = run_case(
        "REGEX-ONLY MATCHING",
        keywords=[],
        regex_patterns=[r"\bwithdraw\b"],
    )
    assert regex_result.collected_count > 0
    assert regex_result.match_stats["keyword_only"] == 0
    assert regex_result.match_stats["both_matches"] == 0

    # 3. Combined matching: either method can qualify a post.
    combined_result = run_case(
        "COMBINED KEYWORD OR REGEX MATCHING",
        keywords=["financial crisis"],
        regex_patterns=[r"\bfinancial\s+crisis\b"],
    )
    assert combined_result.collected_count > 0
    assert combined_result.match_stats["both_matches"] > 0

    print("\n===== TEST SUMMARY =====")
    print("PASS: keyword-only matching")
    print("PASS: regex-only matching")
    print("PASS: combined keyword OR regex matching")
    print("PASS: X platform and synthetic source validation")
    print("\nAll X collector tests passed.")


if __name__ == "__main__":
    main()
