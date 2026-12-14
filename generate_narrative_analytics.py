import sqlite3
import json
import csv
from pathlib import Path
from collections import Counter, defaultdict

from detection.evaluate_competitive_narratives import NARRATIVE_QUERIES
from detection.narrative_rule_engine import classify_with_evidence
from processing.hybrid_search import semantic_search

INVESTIGATION_ID = 2
THRESHOLD = 0.50

DB_PATH = Path("socialwatch.db")
EXPORT_DIR = Path("exports")
EXPORT_DIR.mkdir(exist_ok=True)

# Load posts from the selected investigation.
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

posts = [
    dict(row) for row in conn.execute("""
        SELECT
            p.post_id,
            p.platform,
            p.username,
            p.text,
            p.published_at,
            p.url,
            p.likes,
            p.shares,
            p.views,
            p.comments
        FROM investigation_posts ip
        JOIN posts p ON p.post_id = ip.post_id
        WHERE ip.investigation_id = ?
        ORDER BY p.published_at
    """, (INVESTIGATION_ID,))
]

conn.close()

if not posts:
    raise SystemExit("No posts found for this investigation.")

print(f"Loaded {len(posts)} posts.")
print("Scoring narrative categories...")

# Score every post against the existing narrative queries.
scores_by_category = {}

for category, queries in NARRATIVE_QUERIES.items():
    query_scores = [
        semantic_search(query, posts)
        for query in queries
    ]

    scores_by_category[category] = [
        max(float(scores[i]) for scores in query_scores)
        for i in range(len(posts))
    ]

# Apply the existing hybrid narrative classifier.
classified_posts = []

for i, post in enumerate(posts):
    semantic_scores = {
        category: scores_by_category[category][i]
        for category in NARRATIVE_QUERIES
    }

    result = classify_with_evidence(
        post.get("text") or "",
        semantic_scores,
        threshold=THRESHOLD
    )

    classified_posts.append({
        **post,
        "narratives": result["predicted"],
        "evidence": result["evidence"],
        "needs_review": result["needs_review"],
        "review_candidate": result["review_candidate"],
        "review_reasons": result["review_reasons"]
    })

# Build aggregate reports.
category_counts = Counter()
daily_counts = defaultdict(int)
platform_counts = defaultdict(int)
review_count = 0

for post in classified_posts:
    if post["needs_review"]:
        review_count += 1

    date = (post.get("published_at") or "")[:10]

    for category in post["narratives"]:
        category_counts[category] += 1
        daily_counts[(date, category)] += 1
        platform_counts[(post["platform"], category)] += 1

# Category summary.
summary = {
    "investigation_id": INVESTIGATION_ID,
    "total_posts": len(posts),
    "threshold": THRESHOLD,
    "classification_method": "Existing semantic search + hybrid narrative rules",
    "posts_needing_analyst_review": review_count,
    "narrative_counts": dict(category_counts),
    "daily_volume": [
        {"date": date, "narrative": category, "count": count}
        for (date, category), count in sorted(daily_counts.items())
    ],
    "platform_breakdown": [
        {"platform": platform, "narrative": category, "count": count}
        for (platform, category), count in sorted(platform_counts.items())
    ],
    "classified_posts": classified_posts
}

# Save JSON.
json_path = EXPORT_DIR / "narrative_analytics_investigation_2.json"
with json_path.open("w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

# Save daily volume CSV.
daily_path = EXPORT_DIR / "narrative_daily_volume.csv"
with daily_path.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(
        f, fieldnames=["date", "narrative", "count"]
    )
    writer.writeheader()
    writer.writerows(summary["daily_volume"])

# Save platform breakdown CSV.
platform_path = EXPORT_DIR / "narrative_platform_breakdown.csv"
with platform_path.open("w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(
        f, fieldnames=["platform", "narrative", "count"]
    )
    writer.writeheader()
    writer.writerows(summary["platform_breakdown"])

# Save individual classified posts CSV.
posts_path = EXPORT_DIR / "narrative_classified_posts.csv"
with posts_path.open("w", newline="", encoding="utf-8-sig") as f:
    fields = [
        "post_id", "platform", "username", "published_at",
        "text", "url", "narratives", "evidence",
        "needs_review", "review_candidate", "review_reasons"
    ]
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for post in classified_posts:
        row = dict(post)
        row["narratives"] = "; ".join(post["narratives"])
        row["evidence"] = json.dumps(post["evidence"], ensure_ascii=False)
        row["review_reasons"] = "; ".join(post["review_reasons"])
        writer.writerow({field: row.get(field) for field in fields})

print("\nNARRATIVE ANALYTICS COMPLETE")
print("=" * 45)
print("Investigation:", INVESTIGATION_ID)
print("Posts analysed:", len(posts))
print("Threshold:", THRESHOLD)
print("Posts needing review:", review_count)

print("\nNarrative counts:")
for category in NARRATIVE_QUERIES:
    print(f"{category}: {category_counts[category]}")

print("\nPlatform breakdown:")
for platform, category in sorted(platform_counts):
    print(f"{platform} | {category}: {platform_counts[(platform, category)]}")

print("\nFiles generated:")
for path in [json_path, daily_path, platform_path, posts_path]:
    print(path)
