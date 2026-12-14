import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import get_connection

with get_connection() as connection:
    rows = connection.execute("""
        SELECT
            platform,
            source_type,
            COUNT(*) AS duplicate_groups,
            SUM(total_rows) AS rows_in_duplicate_groups
        FROM (
            SELECT
                platform,
                source_type,
                external_post_id,
                COUNT(*) AS total_rows
            FROM posts
            WHERE external_post_id IS NOT NULL
              AND external_post_id != ''
            GROUP BY platform, source_type, external_post_id
            HAVING COUNT(*) > 1
        )
        GROUP BY platform, source_type
        ORDER BY platform, source_type
    """).fetchall()

    for row in rows:
        print(
            f"Platform: {row['platform']} | "
            f"Source: {row['source_type']} | "
            f"Duplicate groups: {row['duplicate_groups']} | "
            f"Rows involved: {row['rows_in_duplicate_groups']}"
        )