
import sys
from pathlib import Path

# Add SocialWatch project root to Python path
BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection


connection = get_connection()

try:
    print("\n===== INVESTIGATION RECORDS =====")

    investigations = connection.execute(
        """
        SELECT investigation_id, topic, platforms, status
        FROM investigations
        ORDER BY investigation_id DESC
        LIMIT 5
        """
    ).fetchall()

    for row in investigations:
        print(dict(row))

    print("\n===== ACCOUNT RECORDS =====")

    accounts = connection.execute(
        """
        SELECT account_id, platform, username,
               external_account_id
        FROM accounts
        ORDER BY account_id DESC
        LIMIT 5
        """
    ).fetchall()

    for row in accounts:
        print(dict(row))

    print("\n===== POST COUNT BY INVESTIGATION =====")

    counts = connection.execute(
        """
        SELECT investigation_id, platform,
               COUNT(*) AS total_posts
        FROM posts
        GROUP BY investigation_id, platform
        ORDER BY investigation_id DESC
        LIMIT 10
        """
    ).fetchall()

    for row in counts:
        print(dict(row))

    print("\n===== SAMPLE SAVED POSTS =====")

    posts = connection.execute(
        """
        SELECT external_post_id, username,
               published_at,
               substr(text, 1, 100) AS text_preview
        FROM posts
        WHERE investigation_id = 5
        LIMIT 3
        """
    ).fetchall()

    for row in posts:
        print(dict(row))

finally:
    connection.close()
