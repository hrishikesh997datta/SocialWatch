import sqlite3
from pathlib import Path

p = Path("demo_runtime/socialwatch_demo.db")
print("Database exists:", p.exists())

if p.exists():
    c = sqlite3.connect(p)

    print("Investigation:",
          c.execute(
              "SELECT investigation_id, topic, status FROM investigations"
          ).fetchall())

    print("Posts linked to investigation 1:",
          c.execute(
              "SELECT COUNT(*) FROM investigation_posts WHERE investigation_id=1"
          ).fetchone()[0])

    print("Database integrity:",
          c.execute("PRAGMA integrity_check").fetchone()[0])

    c.close()
