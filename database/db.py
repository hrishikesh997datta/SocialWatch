
import sqlite3
from pathlib import Path


# Locate the SocialWatch project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Database file location
DB_PATH = BASE_DIR / "socialwatch.db"

# SQL schema location
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection():
    """Create and return a SQLite database connection."""

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    # Enable foreign key validation
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_db():
    """Create database tables and migrate existing relationships."""

    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(
            f"Database schema not found: {SCHEMA_PATH}"
        )

    connection = get_connection()

    try:
        # Create database tables
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        connection.executescript(schema)

        # Backfill existing post-investigation relationships
        connection.execute("""
            INSERT OR IGNORE INTO investigation_posts (
                investigation_id,
                post_id
            )
            SELECT
                investigation_id,
                post_id
            FROM posts
        """)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        # Always close the connection, including when an error occurs
        connection.close()

    print("SocialWatch database initialized successfully!")
    print(f"Database location: {DB_PATH}")


if __name__ == "__main__":
    initialize_db()
