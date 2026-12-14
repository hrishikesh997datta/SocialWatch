import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import get_connection

with get_connection() as connection:

    posts = connection.execute("""
        SELECT COUNT(*) FROM posts
    """).fetchone()[0]

    links = connection.execute("""
        SELECT COUNT(*) FROM investigation_posts
    """).fetchone()[0]

    unlinked = connection.execute("""
        SELECT COUNT(*)
        FROM posts p
        LEFT JOIN investigation_posts ip
            ON p.post_id = ip.post_id
        WHERE ip.post_id IS NULL
    """).fetchone()[0]

    orphan_links = connection.execute("""
        SELECT COUNT(*)
        FROM investigation_posts ip
        LEFT JOIN posts p ON ip.post_id = p.post_id
        WHERE p.post_id IS NULL
    """).fetchone()[0]

    print("Total posts:", posts)
    print("Investigation-post links:", links)
    print("Posts without investigation links:", unlinked)
    print("Orphan relationship links:", orphan_links)