
"""
SocialWatch - Synthetic Data Database Seeder

Generates fictional social media data and stores it in SQLite.
Ground-truth labels are stored separately for evaluation.
"""

import json
from datetime import date
from pathlib import Path

from collectors.synthetic_generator import generate_demo_data
from database.db import get_connection, initialize_db


def seed_database(topic, start_date, end_date):
    # Generate synthetic data
    data = generate_demo_data(
        topic=topic,
        start_date=start_date,
        end_date=end_date
    )

    accounts = data["accounts"]
    posts = data["posts"]
    ground_truth = data["ground_truth"]

    platforms = sorted({post["platform"] for post in posts})
    platforms_json = json.dumps(platforms)

    start_text = start_date.isoformat()
    end_text = end_date.isoformat()

    initialize_db()

    with get_connection() as connection:

        # Find an existing investigation with the same parameters.
        existing = connection.execute(
            """
            SELECT investigation_id
            FROM investigations
            WHERE topic = ?
              AND start_date = ?
              AND end_date = ?
              AND platforms = ?
            """,
            (topic, start_text, end_text, platforms_json)
        ).fetchone()

        if existing:
            investigation_id = existing["investigation_id"]

            # Remove previous posts for this investigation.
            connection.execute(
                "DELETE FROM posts WHERE investigation_id = ?",
                (investigation_id,)
            )

            print("Existing investigation found. Refreshing its posts.")

        else:
            cursor = connection.execute(
                """
                INSERT INTO investigations
                (topic, start_date, end_date, platforms, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    topic,
                    start_text,
                    end_text,
                    platforms_json,
                    "completed"
                )
            )

            investigation_id = cursor.lastrowid

        # Insert accounts without duplicating existing accounts.
        account_ids = {}

        for account in accounts:
            connection.execute(
                """
                INSERT OR IGNORE INTO accounts
                (
                    platform,
                    external_account_id,
                    username,
                    display_name,
                    account_created_at,
                    profile_image_url,
                    followers,
                    source_type,
                    metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account["platform"],
                    account["external_account_id"],
                    account["username"],
                    account["display_name"],
                    account["account_created_at"],
                    account["profile_image_url"],
                    account["followers"],
                    account["source_type"],
                    json.dumps({
                        "generator": "SocialWatch synthetic generator"
                    })
                )
            )

            # Retrieve the database account ID.
            row = connection.execute(
                """
                SELECT account_id
                FROM accounts
                WHERE platform = ? AND external_account_id = ?
                """,
                (
                    account["platform"],
                    account["external_account_id"]
                )
            ).fetchone()

            account_ids[account["external_account_id"]] = row["account_id"]

        # Insert generated posts.
        for post in posts:
            account_id = account_ids[post["external_account_id"]]

            connection.execute(
                """
                INSERT INTO posts
                (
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
                    investigation_id,
                    post["platform"],
                    post["external_post_id"],
                    account_id,
                    post["username"],
                    post["text"],
                    post["published_at"],
                    post["url"],
                    post["likes"],
                    post["shares"],
                    post["views"],
                    post["comments"],
                    post["media_type"],
                    post["media_urls_json"],
                    post["language"],
                    post["source_type"],
                    json.dumps({
                        "generator": "SocialWatch synthetic generator"
                    })
                )
            )

    # Store ground-truth labels separately.
    base_dir = Path(__file__).resolve().parent.parent
    output_dir = base_dir / "sample_data"
    output_dir.mkdir(exist_ok=True)

    ground_truth_path = output_dir / "ground_truth.json"

    ground_truth_path.write_text(
        json.dumps(ground_truth, indent=4),
        encoding="utf-8"
    )

    print("\nSocialWatch database seeding completed!")
    print("----------------------------------------")
    print("Investigation ID:", investigation_id)
    print("Topic:", topic)
    print("Accounts processed:", len(accounts))
    print("Posts inserted:", len(posts))
    print("Platforms:", ", ".join(platforms))
    print("Ground truth saved to:", ground_truth_path)


if __name__ == "__main__":
    seed_database(
        topic="Acme Bank",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 7)
    )
