
"""
SocialWatch - Repository Validation Tests

Tests invalid collection data without writing to SQLite.
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from collectors.base_collector import (
    CollectionRequest,
    CollectionResult,
    CollectedPost
)

from database.repository import validate_collection


def make_request(platform="telegram"):
    return CollectionRequest(
        topic="Acme Bank",
        keywords=["Acme"],
        start_date="2026-12-01",
        end_date="2026-12-09",
        platform=platform
    )


def make_post(
    platform="telegram",
    source_type="live",
    text="Example public social media post"
):
    return CollectedPost(
        platform=platform,
        external_post_id="TEST-001",
        username="test_account",
        text=text,
        published_at="2026-12-09T10:00:00+00:00",
        external_account_id="TEST-ACCOUNT-001",
        source_type=source_type
    )


def make_result(post, platform="telegram"):
    return CollectionResult(
        platform=platform,
        status="completed",
        posts=[post]
    )


def run_test(name, request, result, should_pass):
    try:
        validate_collection(request, result)

        if should_pass:
            print(f"PASS: {name}")
        else:
            print(f"FAIL: {name} - Invalid data was accepted.")

    except (ValueError, AttributeError) as error:
        if should_pass:
            print(f"FAIL: {name} - {error}")
        else:
            print(f"PASS: {name} - Rejected correctly: {error}")


def main():
    print("\n===== REPOSITORY VALIDATION TESTS =====\n")

    # 1. Valid collection
    run_test(
        "Valid Telegram collection",
        make_request(),
        make_result(make_post()),
        True
    )

    # 2. Unsupported platform
    run_test(
        "Unsupported platform",
        make_request("facebook"),
        make_result(make_post()),
        False
    )

    # 3. Post platform mismatch
    run_test(
        "Post platform mismatch",
        make_request("telegram"),
        make_result(make_post(platform="x")),
        False
    )

    # 4. Invalid source type
    run_test(
        "Invalid source type",
        make_request(),
        make_result(make_post(source_type="unknown")),
        False
    )

    # 5. Empty post text
    run_test(
        "Empty post text",
        make_request(),
        make_result(make_post(text="   ")),
        False
    )

    print("\n===== TESTS COMPLETED =====")


if __name__ == "__main__":
    main()
