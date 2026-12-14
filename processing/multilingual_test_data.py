
"""
SocialWatch - Multilingual Synthetic Test Dataset

Adds fictional posts in:
English, Russian, Simplified Chinese, Traditional Chinese,
Korean and Arabic.

These posts are for testing cross-language semantic search.
They are NOT real social media observations.
"""

import json
from datetime import datetime, timezone

from database.db import get_connection


INVESTIGATION_ID = 2

MULTILINGUAL_POSTS = [
    {
        "id": "MLTEST-EN-001",
        "platform": "X",
        "language": "en",
        "text": (
            "Customers are being urged to withdraw their deposits "
            "because the bank's financial position is causing concern."
        )
    },
    {
        "id": "MLTEST-RU-001",
        "platform": "Telegram",
        "language": "ru",
        "text": (
            "Клиентам советуют срочно снять деньги со счетов, "
            "поскольку финансовое положение банка вызывает опасения."
        )
    },
    {
        "id": "MLTEST-ZH-001",
        "platform": "YouTube",
        "language": "zh",
        "text": (
            "由于银行的财务状况令人担忧，"
            "客户被建议尽快取出存款。"
        )
    },
    {
        "id": "MLTEST-ZHTW-001",
        "platform": "X",
        "language": "zh-TW",
        "text": (
            "由於銀行的財務狀況令人擔憂，"
            "客戶被建議儘快提取存款。"
        )
    },
    {
        "id": "MLTEST-KO-001",
        "platform": "Telegram",
        "language": "ko",
        "text": (
            "은행의 재정 상태가 우려된다는 이유로 "
            "고객들에게 예금을 서둘러 인출하라고 권고하고 있습니다."
        )
    },
    {
        "id": "MLTEST-AR-001",
        "platform": "YouTube",
        "language": "ar",
        "text": (
            "يُنصح العملاء بسحب أموالهم من البنك بسرعة "
            "بسبب مخاوف بشأن وضعه المالي."
        )
    }
]


def seed_multilingual_posts():

    print("SOCIALWATCH - MULTILINGUAL TEST DATA")
    print("------------------------------------")

    with get_connection() as connection:

        investigation = connection.execute(
            """
            SELECT investigation_id, topic
            FROM investigations
            WHERE investigation_id = ?
            """,
            (INVESTIGATION_ID,)
        ).fetchone()

        if investigation is None:
            raise ValueError(
                f"Investigation {INVESTIGATION_ID} does not exist."
            )

        accounts = connection.execute(
            """
            SELECT account_id, username, platform
            FROM accounts
            ORDER BY account_id
            """
        ).fetchall()

        account_by_platform = {}

        for account in accounts:
            account_by_platform.setdefault(
                account["platform"], account
            )

        inserted = 0
        skipped = 0

        for item in MULTILINGUAL_POSTS:

            existing = connection.execute(
                """
                SELECT post_id
                FROM posts
                WHERE external_post_id = ?
                """,
                (item["id"],)
            ).fetchone()

            if existing:
                skipped += 1
                continue

            account = account_by_platform.get(
                item["platform"]
            )

            if account is None:
                raise ValueError(
                    f"No account found for {item['platform']}."
                )

            published_at = datetime(
                2026, 12, 5, 10, 0,
                tzinfo=timezone.utc
            ).isoformat()

            connection.execute(
                """
                INSERT INTO posts (
                    investigation_id,
                    platform,
                    external_post_id,
                    account_id,
                    username,
                    text,
                    published_at,
                    url,
                    likes,
                    shares,
                    views,
                    comments,
                    media_type,
                    media_urls_json,
                    language,
                    source_type,
                    raw_metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    INVESTIGATION_ID,
                    item["platform"],
                    item["id"],
                    account["account_id"],
                    account["username"],
                    item["text"],
                    published_at,
                    (
                        "https://demo.socialwatch.local/"
                        + item["platform"].lower()
                        + "/"
                        + item["id"]
                    ),
                    0,
                    0,
                    0,
                    0,
                    "text",
                    None,
                    item["language"],
                    "synthetic",
                    json.dumps({
                        "test_dataset": "multilingual",
                        "test_record": True
                    }, ensure_ascii=False)
                )
            )

            inserted += 1

        connection.commit()

    print("Investigation:", INVESTIGATION_ID)
    print("Organisation:", investigation["topic"])
    print("New multilingual posts inserted:", inserted)
    print("Existing test posts skipped:", skipped)
    print("Languages: en, ru, zh, zh-TW, ko, ar")
    print("Source type: synthetic")
    print("\nMultilingual test data seeding completed!")


if __name__ == "__main__":
    seed_multilingual_posts()
