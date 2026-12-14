
import tempfile
from pathlib import Path

import database.db as db
from collectors.x_collector import XCollector
from collectors.base_collector import CollectionRequest
from database.repository import save_collection

with tempfile.TemporaryDirectory() as temp_dir:
    db.DB_PATH = Path(temp_dir) / "socialwatch_test.db"

    db.initialize_db()

    request = CollectionRequest(
        topic="banking",
        keywords=["banking"],
        start_date="2026-12-01",
        end_date="2026-12-13",
        platform="x",
        sources=["sim_user_g1_3"]
    )

    collector = XCollector()

    result1 = collector.collect(request)
    result2 = collector.collect(request)

    print("\nCOLLECTION 1:", result1.status, result1.collected_count)
    print("COLLECTION 2:", result2.status, result2.collected_count)

    ids1 = sorted(str(p.external_post_id) for p in result1.posts)
    ids2 = sorted(str(p.external_post_id) for p in result2.posts)
    print("SAME POST IDS:", ids1 == ids2)

    first = save_collection(request, result1)
    second = save_collection(request, result2)

    print("\nFIRST SAVE:", first)
    print("SECOND SAVE:", second)

    connection = db.get_connection()
    try:
        post_count = connection.execute(
            "SELECT COUNT(*) FROM posts WHERE platform = 'x'"
        ).fetchone()[0]

        link_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE p.platform = 'x'
            """
        ).fetchone()[0]

        investigation_count = connection.execute(
            "SELECT COUNT(*) FROM investigations WHERE topic = 'banking'"
        ).fetchone()[0]

        print("\nDATABASE VERIFICATION")
        print("X POSTS:", post_count)
        print("INVESTIGATION LINKS:", link_count)
        print("INVESTIGATIONS:", investigation_count)

    finally:
        connection.close()
