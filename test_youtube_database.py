
import tempfile
from pathlib import Path

import database.db as db
from collectors.youtube_collector import YouTubeCollector
from collectors.base_collector import CollectionRequest
from database.repository import save_collection


with tempfile.TemporaryDirectory() as temp_dir:

    # Use an isolated database
    db.DB_PATH = Path(temp_dir) / "youtube_test.db"

    db.initialize_db()

    request = CollectionRequest(
        topic="banking",
        keywords=["banking"],
        start_date="2026-12-01",
        end_date="2026-12-13",
        platform="youtube",
        sources=["SIM-YT-CHANNEL-001"]
    )

    collector = YouTubeCollector()

    # Run collection twice
    result1 = collector.collect(request)
    result2 = collector.collect(request)

    print("\n===== COLLECTION RESULTS =====")
    print("FIRST COLLECTION:", result1.status, result1.collected_count)
    print("SECOND COLLECTION:", result2.status, result2.collected_count)

    ids1 = sorted(str(p.external_post_id) for p in result1.posts)
    ids2 = sorted(str(p.external_post_id) for p in result2.posts)

    print("SAME VIDEO IDS:", ids1 == ids2)

    # Save both collection results
    first = save_collection(request, result1)
    second = save_collection(request, result2)

    print("\n===== SAVE RESULTS =====")
    print("FIRST SAVE:", first)
    print("SECOND SAVE:", second)

    # Verify database records
    connection = db.get_connection()

    try:
        video_count = connection.execute(
            "SELECT COUNT(*) FROM posts WHERE platform = 'youtube'"
        ).fetchone()[0]

        account_count = connection.execute(
            "SELECT COUNT(*) FROM accounts WHERE platform = 'youtube'"
        ).fetchone()[0]

        link_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE p.platform = 'youtube'
            """
        ).fetchone()[0]

        investigation_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM investigations
            WHERE topic = 'banking'
            """
        ).fetchone()[0]

        print("\n===== DATABASE VERIFICATION =====")
        print("YOUTUBE VIDEOS:", video_count)
        print("YOUTUBE CHANNELS:", account_count)
        print("INVESTIGATION LINKS:", link_count)
        print("INVESTIGATIONS:", investigation_count)

    finally:
        connection.close()
