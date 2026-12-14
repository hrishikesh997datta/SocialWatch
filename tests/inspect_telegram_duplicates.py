import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import get_connection

with get_connection() as connection:
    rows = connection.execute("""
        SELECT
            external_post_id,
            COUNT(*) AS occurrences,
            COUNT(DISTINCT text) AS distinct_texts,
            COUNT(DISTINCT published_at) AS distinct_dates,
            GROUP_CONCAT(investigation_id) AS investigations
        FROM posts
        WHERE platform = 'telegram'
          AND source_type = 'live'
          AND external_post_id IS NOT NULL
          AND external_post_id != ''
        GROUP BY external_post_id
        HAVING COUNT(*) > 1
        ORDER BY occurrences DESC
        LIMIT 10
    """).fetchall()

    for row in rows:
        print("-" * 60)
        print("External ID:", row["external_post_id"])
        print("Occurrences:", row["occurrences"])
        print("Distinct texts:", row["distinct_texts"])
        print("Distinct publication dates:", row["distinct_dates"])
        print("Investigations:", row["investigations"])