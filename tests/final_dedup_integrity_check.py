
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import get_connection

print("\n===== FINAL DATABASE INTEGRITY CHECK =====")

with get_connection() as connection:

    total_posts = connection.execute("""
        SELECT COUNT(*) FROM posts
    """).fetchone()[0]

    total_links = connection.execute("""
        SELECT COUNT(*) FROM investigation_posts
    """).fetchone()[0]

    unlinked_posts = connection.execute("""
        SELECT COUNT(*)
        FROM posts p
        LEFT JOIN investigation_posts ip
            ON p.post_id = ip.post_id
        WHERE ip.post_id IS NULL
    """).fetchone()[0]

    orphan_links = connection.execute("""
        SELECT COUNT(*)
        FROM investigation_posts ip
        LEFT JOIN posts p
            ON ip.post_id = p.post_id
        WHERE p.post_id IS NULL
    """).fetchone()[0]

    foreign_key_errors = connection.execute("""
        PRAGMA foreign_key_check
    """).fetchall()

    print("Total posts:", total_posts)
    print("Total investigation links:", total_links)
    print("Unlinked posts:", unlinked_posts)
    print("Orphan links:", orphan_links)
    print("Foreign key violations:", len(foreign_key_errors))

    if (
        unlinked_posts == 0
        and orphan_links == 0
        and len(foreign_key_errors) == 0
    ):
        print("\nPASS: Database integrity verified.")
    else:
        print("\nFAIL: Database integrity issues detected.")
