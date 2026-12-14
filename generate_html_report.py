import argparse
import sqlite3
import json
import html
import re
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime

BASE = Path(__file__).resolve().parent
EXPORT = BASE / "exports"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate a SocialWatch HTML report for an investigation."
    )
    parser.add_argument(
        "--investigation-id",
        type=int,
        help="Investigation ID. Defaults to the latest investigation in the database."
    )
    parser.add_argument(
        "--db",
        type=Path,
        help="SQLite database path. Defaults to demo_runtime/socialwatch_demo.db when present."
    )
    return parser.parse_args()


ARGS = parse_args()
DB = (ARGS.db if ARGS.db else (
    BASE / "demo_runtime" / "socialwatch_demo.db"
    if (BASE / "demo_runtime" / "socialwatch_demo.db").exists()
    else BASE / "socialwatch.db"
))
if not DB.is_absolute():
    DB = (BASE / DB).resolve()


def load_json(filename):
    path = EXPORT / filename
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def esc(value):
    return html.escape(str(value if value is not None else ""))

def fmt(value):
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"

def make_bar_chart(title, rows, label_key, value_key):
    if not rows:
        return f"<section><h3>{esc(title)}</h3><p>No data available.</p></section>"

    maximum = max((float(r.get(value_key) or 0) for r in rows), default=1)
    maximum = max(maximum, 1)
    content = []

    for row in rows:
        label = esc(row.get(label_key, "Unknown"))
        value = float(row.get(value_key) or 0)
        width = max(1, value / maximum * 100)
        content.append(f"""
        <div class="bar-row">
          <div class="bar-label">{label}</div>
          <div class="bar-track">
            <div class="bar-fill" style="width:{width:.2f}%"></div>
          </div>
          <div class="bar-value">{fmt(value)}</div>
        </div>
        """)

    return f"""
    <section class="panel">
      <h3>{esc(title)}</h3>
      {''.join(content)}
    </section>
    """

# Read investigation-specific information from SQLite.
if not DB.exists():
    raise SystemExit(f"Database not found: {DB}")

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

if ARGS.investigation_id is None:
    latest = conn.execute("""
        SELECT investigation_id
        FROM investigations
        ORDER BY investigation_id DESC
        LIMIT 1
    """).fetchone()
    if not latest:
        conn.close()
        raise SystemExit("No investigations were found in the database.")
    INVESTIGATION_ID = int(latest["investigation_id"])
else:
    INVESTIGATION_ID = ARGS.investigation_id

investigation = conn.execute("""
    SELECT * FROM investigations
    WHERE investigation_id = ?
""", (INVESTIGATION_ID,)).fetchone()

if not investigation:
    conn.close()
    raise SystemExit(f"Investigation {INVESTIGATION_ID} was not found in {DB}.")

# Load only exports belonging to the selected investigation.
# Support both the legacy analytics schema and the current narrative detector schema.
narrative = (
    load_json(f"narrative_analytics_investigation_{INVESTIGATION_ID}.json")
    or load_json(f"narratives_investigation_{INVESTIGATION_ID}.json")
)
coordination = load_json(f"coordination_detection_investigation_{INVESTIGATION_ID}.json")
graph = load_json(f"coordination_relationship_graph_investigation_{INVESTIGATION_ID}.json")

missing_analysis = []
if not narrative:
    missing_analysis.append("narrative analytics")
if not coordination:
    missing_analysis.append("coordination analysis")
if not graph:
    missing_analysis.append("coordination relationship graph")

posts = conn.execute("""
    SELECT p.*
    FROM investigation_posts ip
    JOIN posts p ON p.post_id = ip.post_id
    WHERE ip.investigation_id = ?
    ORDER BY p.published_at
""", (INVESTIGATION_ID,)).fetchall()

platform_rows = conn.execute("""
    SELECT p.platform,
           COUNT(*) AS posts,
           COUNT(DISTINCT p.account_id) AS accounts,
           MIN(p.published_at) AS first_post,
           MAX(p.published_at) AS last_post
    FROM investigation_posts ip
    JOIN posts p ON p.post_id = ip.post_id
    WHERE ip.investigation_id = ?
    GROUP BY p.platform
    ORDER BY p.platform
""", (INVESTIGATION_ID,)).fetchall()

# Include planned platforms even when a platform returned zero matching posts.
try:
    planned_platforms = json.loads(investigation["platforms"] or "[]")
except (TypeError, json.JSONDecodeError):
    planned_platforms = []
platform_rows = [
    {
        "platform": row["platform"],
        "posts": row["posts"],
        "accounts": row["accounts"],
        "first_post": row["first_post"],
        "last_post": row["last_post"],
    }
    for row in platform_rows
]
observed_platforms = {str(row["platform"]).lower() for row in platform_rows}
for platform in planned_platforms:
    if str(platform).lower() not in observed_platforms:
        platform_rows.append({
            "platform": platform,
            "posts": 0,
            "accounts": 0,
            "first_post": None,
            "last_post": None,
        })
platform_rows.sort(key=lambda row: str(row["platform"]).lower())
platforms_with_posts = sum(1 for row in platform_rows if int(row["posts"] or 0) > 0)

account_rows = conn.execute("""
    SELECT p.platform, p.username,
           COUNT(*) AS posts,
           MIN(p.published_at) AS first_seen,
           MAX(p.published_at) AS last_seen,
           SUM(COALESCE(p.likes, 0)) AS likes,
           SUM(COALESCE(p.comments, 0)) AS comments,
           SUM(COALESCE(p.shares, 0)) AS shares,
           SUM(COALESCE(p.views, 0)) AS views
    FROM investigation_posts ip
    JOIN posts p ON p.post_id = ip.post_id
    WHERE ip.investigation_id = ?
    GROUP BY p.platform, p.username
    ORDER BY posts DESC
""", (INVESTIGATION_ID,)).fetchall()

conn.close()

# Summary values.
total_posts = len(posts)
total_accounts = len(account_rows)

# Current narrative detector exports cluster summaries under "narratives";
# the older analytics export used "narrative_counts".
narrative_clusters = narrative.get("narratives", [])
legacy_narrative_counts = narrative.get("narrative_counts", {})
if narrative_clusters:
    total_narrative_assignments = sum(
        int(item.get("post_count", 0) or 0) for item in narrative_clusters
    )
else:
    total_narrative_assignments = sum(
        int(value or 0) for value in legacy_narrative_counts.values()
    )

# None means the active export does not provide this metric.
review_count = narrative.get("posts_needing_analyst_review")

platform_summary = [
    {
        "platform": row["platform"],
        "posts": row["posts"],
        "accounts": row["accounts"]
    }
    for row in platform_rows
]

if narrative_clusters:
    narrative_summary = [
        {
            "narrative": item.get("narrative_id", "Unknown"),
            "count": int(item.get("post_count", 0) or 0)
        }
        for item in narrative_clusters
    ]
else:
    narrative_summary = [
        {"narrative": key.replace("_", " ").title(), "count": value}
        for key, value in legacy_narrative_counts.items()
    ]

daily = narrative.get("daily_volume", [])
daily_totals = defaultdict(int)
for item in daily:
    daily_totals[item["date"]] += item["count"]

daily_rows = [
    {"date": date, "count": count}
    for date, count in sorted(daily_totals.items())
]

# Coordination results: exploratory evidence, not proof.
pairs = coordination.get("account_pairs", [])
pairs = sorted(
    pairs,
    key=lambda item: float(item.get("coordination_indicator_score") or 0),
    reverse=True
)

coord_summary = coordination.get("summary", {})
levels = Counter(
    str(pair.get("indicator_level", "unknown")).lower()
    for pair in pairs
)

def account_pair_table(records):
    rows = []
    for pair in records:
        score = pair.get("coordination_indicator_score", 0)
        components = pair.get("score_components", {})
        rows.append(f"""
        <tr>
          <td>{esc(pair.get('platform_a'))}: {esc(pair.get('account_a'))}</td>
          <td>{esc(pair.get('platform_b'))}: {esc(pair.get('account_b'))}</td>
          <td>{esc(score)}</td>
          <td>{esc(pair.get('indicator_level'))}</td>
          <td>{fmt(pair.get('similar_post_pair_count'))}</td>
          <td>{fmt(pair.get('temporally_correlated_pair_count'))}</td>
          <td>{fmt(len(pair.get('shared_hashtags', [])))}</td>
          <td>{fmt(len(pair.get('shared_outbound_urls', [])))}</td>
          <td><details><summary>View evidence</summary>
            <pre>{esc(json.dumps(components, indent=2, ensure_ascii=False))}</pre>
            <p>{esc(pair.get('interpretation', ''))}</p>
          </details></td>
        </tr>
        """)
    return "".join(rows)

# Per-post classifications are present only in the legacy analytics export.
# The current detector export contains cluster summaries and post IDs, not full
# per-post classification records.
classified_posts = narrative.get("classified_posts", [])

# Cross-platform narrative timeline derived from the classified posts.
# Counts are grouped by observed publication date, narrative and platform.
timeline_counts = defaultdict(lambda: defaultdict(Counter))
timeline_dates = set()
timeline_categories = set()

for post in classified_posts:
    timestamp = post.get("published_at") or ""
    date = timestamp[:10]
    platform = (post.get("platform") or "unknown").lower()
    if not date:
        continue
    timeline_dates.add(date)
    for category in post.get("narratives", []):
        timeline_categories.add(category)
        timeline_counts[date][category][platform] += 1

timeline_platforms = ["telegram", "x", "youtube"]
timeline_rows = []
for date in sorted(timeline_dates):
    for category in sorted(timeline_categories):
        counts = timeline_counts[date][category]
        if not any(counts.values()):
            continue
        timeline_rows.append(
            "<tr>"
            f"<td>{esc(date)}</td>"
            f"<td>{esc(category.replace('_', ' ').title())}</td>"
            + "".join(f"<td>{fmt(counts.get(platform, 0))}</td>" for platform in timeline_platforms)
            + f"<td>{fmt(sum(counts.values()))}</td>"
            + "</tr>"
        )

# Per-narrative daily series for a compact visual timeline.
timeline_chart_sections = []
for category in sorted(timeline_categories):
    daily_max = max(
        (
            sum(timeline_counts[date][category].get(platform, 0) for platform in timeline_platforms)
            for date in timeline_dates
        ),
        default=0
    )
    daily_max = max(daily_max, 1)
    date_bars = []
    for date in sorted(timeline_dates):
        counts = timeline_counts[date][category]
        values = [counts.get(platform, 0) for platform in timeline_platforms]
        total = sum(values)
        if total == 0:
            continue
        segments = []
        for platform, value in zip(timeline_platforms, values):
            if value:
                width = value / daily_max * 100
                segments.append(
                    f'<span class="timeline-segment {platform}" style="width:{width:.2f}%" '
                    f'title="{platform.title()}: {value}"></span>'
                )
        date_bars.append(
            f'<div class="timeline-row"><div class="timeline-date">{esc(date)}</div>'
            f'<div class="timeline-track">{"".join(segments)}</div>'
            f'<div class="timeline-total">{total}</div></div>'
        )
    timeline_chart_sections.append(
        f'<section class="panel timeline-panel"><h3>{esc(category.replace("_", " ").title())}</h3>'
        f'{"".join(date_bars) if date_bars else "<p>No data available.</p>"}</section>'
    )

post_rows = []

for post in classified_posts:
    labels = ", ".join(
        str(x).replace("_", " ").title()
        for x in post.get("narratives", [])
    ) or "Unclassified"

    evidence = json.dumps(post.get("evidence", {}), ensure_ascii=False)
    url = post.get("url") or ""

    link = (
        f'<a href="{esc(url)}" target="_blank" rel="noopener">Open post</a>'
        if url.startswith(("https://", "http://"))
        else "Unavailable"
    )

    post_rows.append(f"""
    <tr>
      <td>{esc(post.get('published_at'))}</td>
      <td>{esc(post.get('platform'))}</td>
      <td>{esc(post.get('username'))}</td>
      <td>{esc(labels)}</td>
      <td>{esc(post.get('text'))}</td>
      <td>{'Yes' if post.get('needs_review') else 'No'}</td>
      <td>{link}</td>
      <td><details><summary>Evidence</summary><pre>{esc(evidence)}</pre></details></td>
    </tr>
    """)

# Earliest observed posts per narrative and platform.
earliest_by_narrative = {}
earliest_by_platform = {}

for post in classified_posts:
    timestamp = post.get("published_at") or ""
    if not timestamp:
        continue

    for category in post.get("narratives", []):
        # Earliest observed post across all platforms.
        if (
            category not in earliest_by_narrative
            or timestamp < earliest_by_narrative[category].get("published_at", "")
        ):
            earliest_by_narrative[category] = post

        # Earliest observed post separately on each platform.
        platform = post.get("platform") or "unknown"
        key = (category, platform)

        if (
            key not in earliest_by_platform
            or timestamp < earliest_by_platform[key].get("published_at", "")
        ):
            earliest_by_platform[key] = post


def build_earliest_row(category, scope, platform, post):
    url = post.get("url") or ""
    link = (
        f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Open post</a>'
        if url.startswith(("https://", "http://"))
        else "Unavailable"
    )

    return f"""
    <tr>
      <td>{esc(category.replace("_", " ").title())}</td>
      <td>{esc(scope)}</td>
      <td>{esc(post.get("published_at"))}</td>
      <td>{esc(platform)}</td>
      <td>{esc(post.get("username"))}</td>
      <td>{esc(post.get("text"))}</td>
      <td>{link}</td>
    </tr>
    """


earliest_rows = []

# Overall earliest observed post for each narrative.
for category, post in sorted(earliest_by_narrative.items()):
    earliest_rows.append(
        build_earliest_row(
            category,
            "Overall",
            post.get("platform") or "unknown",
            post
        )
    )

# Earliest observed post for each narrative on each platform.
for (category, platform), post in sorted(earliest_by_platform.items()):
    earliest_rows.append(
        build_earliest_row(
            category,
            "Per platform",
            platform,
            post
        )
    )

# Account activity table.
account_table_rows = []
for account in account_rows:
    account_table_rows.append(f"""
    <tr>
      <td>{esc(account['platform'])}</td>
      <td>{esc(account['username'])}</td>
      <td>{fmt(account['posts'])}</td>
      <td>{esc(account['first_seen'])}</td>
      <td>{esc(account['last_seen'])}</td>
      <td>{fmt(account['likes'])}</td>
      <td>{fmt(account['comments'])}</td>
      <td>{fmt(account['shares'])}</td>
      <td>{fmt(account['views'])}</td>
    </tr>
    """)

# Daily narrative table.
daily_narrative_rows = []
for item in sorted(daily, key=lambda x: (x.get("date", ""), x.get("narrative", ""))):
    daily_narrative_rows.append(f"""
    <tr>
      <td>{esc(item.get('date'))}</td>
      <td>{esc(item.get('narrative', '').replace('_', ' ').title())}</td>
      <td>{fmt(item.get('count'))}</td>
    </tr>
    """)

investigation_platforms = investigation["platforms"]
try:
    investigation_platforms = ", ".join(json.loads(investigation_platforms))
except Exception:
    pass

generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SocialWatch - Investigation {INVESTIGATION_ID}</title>
<style>
:root {{
  --bg: #f3f5f8; --panel: #ffffff; --ink: #182230;
  --muted: #637083; --line: #dce2e9; --accent: #285c9b;
}}
* {{ box-sizing: border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink);
  font:14px/1.5 Arial, sans-serif; }}
header {{ background:#142b46; color:white; padding:28px 5%; }}
header h1 {{ margin:0 0 6px; font-size:26px; }}
header p {{ margin:0; color:#d8e4f2; }}
main {{ max-width:1500px; margin:auto; padding:24px; }}
h2 {{ margin:30px 0 12px; font-size:21px; }}
h3 {{ margin:0 0 15px; font-size:16px; }}
.panel {{ background:var(--panel); border:1px solid var(--line);
  border-radius:10px; padding:18px; margin-bottom:16px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
  gap:12px; }}
.metric {{ background:white; border:1px solid var(--line);
  border-radius:10px; padding:16px; }}
.metric .value {{ font-size:25px; font-weight:700; }}
.metric .label {{ color:var(--muted); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr));
  gap:16px; }}
.bar-row {{ display:grid; grid-template-columns:150px 1fr 42px;
  gap:10px; align-items:center; margin:10px 0; }}
.bar-label {{ color:var(--muted); overflow-wrap:anywhere; }}
.bar-track {{ height:13px; background:#e9edf2; border-radius:10px; overflow:hidden; }}
.bar-fill {{ height:100%; background:var(--accent); border-radius:10px; }}
.bar-value {{ text-align:right; font-weight:bold; }}
.table-wrap {{ overflow-x:auto; background:white; border:1px solid var(--line);
  border-radius:9px; }}
table {{ border-collapse:collapse; width:100%; min-width:850px; }}
th,td {{ border-bottom:1px solid var(--line); padding:9px 11px;
  text-align:left; vertical-align:top; }}
th {{ background:#edf2f7; position:sticky; top:0; }}
td {{ max-width:420px; overflow-wrap:anywhere; }}
tr:last-child td {{ border-bottom:0; }}
.muted {{ color:var(--muted); }}
.warning {{ border-left:4px solid #c18a27; }}
input {{ width:100%; max-width:450px; padding:10px; border:1px solid var(--line);
  border-radius:7px; margin:0 0 12px; }}
details summary {{ cursor:pointer; color:var(--accent); }}
pre {{ white-space:pre-wrap; overflow-wrap:anywhere; font-size:12px; }}
footer {{ color:var(--muted); padding:25px 0; }}
.small {{ font-size:12px; }}
.timeline-legend {{ display:flex; flex-wrap:wrap; gap:14px; margin:8px 0 16px; }}
.legend-item {{ display:flex; align-items:center; gap:6px; color:var(--muted); }}
.legend-swatch {{ width:12px; height:12px; border-radius:3px; display:inline-block; }}
.timeline-row {{ display:grid; grid-template-columns:92px minmax(120px,1fr) 30px; gap:10px; align-items:center; margin:9px 0; }}
.timeline-date {{ color:var(--muted); font-size:12px; }}
.timeline-track {{ display:flex; height:14px; background:#edf1f5; border-radius:8px; overflow:hidden; }}
.timeline-segment {{ display:block; height:100%; min-width:2px; }}
.timeline-segment.telegram, .legend-swatch.telegram {{ background:#2878b5; }}
.timeline-segment.x, .legend-swatch.x {{ background:#252525; }}
.timeline-segment.youtube, .legend-swatch.youtube {{ background:#c83b3b; }}
.timeline-total {{ text-align:right; font-weight:bold; font-size:12px; }}
.timeline-panel {{ min-width:0; }}
@media print {{
  body {{ background:white; }}
  main {{ max-width:none; padding:10px; }}
  .panel,.metric {{ break-inside:avoid; }}
  input {{ display:none; }}
}}
</style>
</head>
<body>
<header>
  <h1>SocialWatch | Investigation Report</h1>
  <p>{esc(investigation['topic'])} Â· Investigation ID {INVESTIGATION_ID}</p>
  <p class="small">Generated {esc(generated_at)} Â· Analytical report based on collected investigation data</p>
</header>
<main>
  {f'<section class="panel warning"><b>Analysis data unavailable:</b> No investigation-specific export was found for: {esc(", ".join(missing_analysis))}. Collection data is shown, but these analysis sections will be incomplete until the relevant modules are run and their exports are generated.</section>' if missing_analysis else ''}
  <section class="cards">
    <div class="metric"><div class="value">{fmt(total_posts)}</div><div class="label">Collected posts</div></div>
    <div class="metric"><div class="value">{fmt(total_accounts)}</div><div class="label">Accounts with posts</div></div>
    <div class="metric"><div class="value">{fmt(platforms_with_posts)}</div><div class="label">Platforms with posts</div></div>
    <div class="metric"><div class="value">{fmt(total_narrative_assignments)}</div><div class="label">Narrative assignments</div></div>
    <div class="metric"><div class="value">{fmt(review_count) if review_count is not None else "Not reported"}</div><div class="label">Posts flagged for review</div></div>
    <div class="metric"><div class="value">{fmt(len(pairs))}</div><div class="label">Account relationships detected</div></div>
  </section>

  <h2>1. Investigation overview</h2>
  <section class="panel">
    <p><b>Topic:</b> {esc(investigation['topic'])}</p>
    <p><b>Date range:</b> {esc(investigation['start_date'])} to {esc(investigation['end_date'])}</p>
    <p><b>Platforms planned:</b> {esc(investigation_platforms)}</p>
    <p><b>Status:</b> {esc(investigation['status'])}</p>
    <p><b>First and last observed posts:</b> {esc(platform_rows[0]['first_post'] if platform_rows else 'N/A')} â€” {esc(max((r['last_post'] or '' for r in platform_rows), default='N/A'))}</p>
  </section>

  <h2>2. Platform activity</h2>
  <div class="grid">
    {make_bar_chart("Posts by platform", platform_summary, "platform", "posts")}
    <section class="panel">
      <h3>Platform details</h3>
      <div class="table-wrap"><table>
      <tr><th>Platform</th><th>Posts</th><th>Accounts</th></tr>
      {''.join(f"<tr><td>{esc(r['platform'])}</td><td>{fmt(r['posts'])}</td><td>{fmt(r['accounts'])}</td></tr>" for r in platform_rows)}
      </table></div>
    </section>
  </div>

  <h2>3. Narrative analysis</h2>
  <section class="panel">
    <p><b>Method:</b> {esc(narrative.get('classification_method') or narrative.get('method') or 'Not recorded in export')}</p>
    <p><b>Threshold:</b> {esc(narrative.get('threshold') if narrative.get('threshold') is not None else 'Not recorded in export')}</p>
    <p><b>Clusters found:</b> {fmt(narrative.get('narrative_clusters_found', len(narrative_clusters)))}</p>
    <p><b>Posts analysed by narrative engine:</b> {fmt(narrative.get('total_posts_analysed'))}</p>
    <p><b>Unclustered posts:</b> {fmt(narrative.get('unclustered_posts'))}</p>
    <p class="muted">Category assignments can overlap: one post may be assigned to more than one narrative, or none.</p>
  </section>
  <div class="grid">
    {make_bar_chart("Narrative category assignments", narrative_summary, "narrative", "count")}
    {make_bar_chart("Daily narrative activity (assignments)", daily_rows, "date", "count")}
  </div>

  <h3>Daily narrative breakdown</h3>
  <div class="table-wrap"><table>
    <tr><th>Date</th><th>Narrative</th><th>Assignments</th></tr>
    {''.join(daily_narrative_rows)}
  </table></div>

  <h2>4. Cross-platform narrative timeline</h2>
  <section class="panel">
    <p>Daily narrative assignments are grouped by observed publication date and platform.
    Each bar is stacked by Telegram, X and YouTube; the number at right is the daily total.</p>
    <div class="timeline-legend">
      <span class="legend-item"><span class="legend-swatch telegram"></span>Telegram</span>
      <span class="legend-item"><span class="legend-swatch x"></span>X</span>
      <span class="legend-item"><span class="legend-swatch youtube"></span>YouTube</span>
    </div>
  </section>
  <div class="grid">
    {''.join(timeline_chart_sections)}
  </div>
  <h3>Daily cross-platform counts</h3>
  <div class="table-wrap"><table>
    <tr><th>Date</th><th>Narrative</th><th>Telegram</th><th>X</th><th>YouTube</th><th>Total</th></tr>
    {''.join(timeline_rows)}
  </table></div>
  <section class="panel warning">
    <b>Interpretation:</b> This timeline shows observed classified-post volume by date and platform.
    It does not establish narrative origin, causal spread, or that activity on one platform caused activity on another.
    Classifications remain subject to analyst review.
  </section>

  <h2>5. Earliest observed posts by narrative</h2>
  <section class="panel warning">
    <b>Interpretation:</b> These are the earliest matching posts found in this investigation's collected dataset.
    They are not confirmed originators and do not prove where a narrative first began.
    <p>Overall identifies the earliest observed post across all platforms.
    Per platform identifies the earliest observed post separately on Telegram, X and YouTube.</p>
  </section>
  <div class="table-wrap"><table>
    <tr>
      <th>Narrative</th><th>Scope</th><th>Published</th><th>Platform</th>
      <th>Account</th><th>Post text</th><th>Link</th>
    </tr>
    {''.join(earliest_rows)}
  </table></div>

  <h2>6. Account activity</h2>
  <section class="panel">
    <p>Basic account activity is calculated directly from Investigation {INVESTIGATION_ID}'s database records.
    It is not a substitute for the separately validated Account Intelligence module.</p>
    <input id="accountSearch" placeholder="Filter accounts by platform or username..." oninput="filterTable('accountSearch','accountTable')">
    <div class="table-wrap"><table id="accountTable">
      <tr><th>Platform</th><th>Account</th><th>Posts</th><th>First seen</th><th>Last seen</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Views</th></tr>
      {''.join(account_table_rows)}
    </table></div>
  </section>

  <h2>7. Coordination analysis</h2>
  <section class="panel warning">
    <b>Experimental indicator only:</b> Similar content, timing and shared metadata can indicate relationships worth investigating.
    They do not prove common control, malicious intent or coordinated inauthentic behaviour.
    The current evaluation showed weak precision and substantial false positives. Treat these relationships as analyst leads, not automated conclusions.
  </section>
  <div class="cards">
    <div class="metric"><div class="value">{fmt(coord_summary.get('account_relationships_found', len(pairs)))}</div><div class="label">Relationships found</div></div>
    <div class="metric"><div class="value">{fmt(coord_summary.get('high_indicator_relationships', levels.get('high', 0)))}</div><div class="label">High indicators</div></div>
    <div class="metric"><div class="value">{fmt(coord_summary.get('moderate_indicator_relationships', levels.get('moderate', 0)))}</div><div class="label">Moderate indicators</div></div>
    <div class="metric"><div class="value">{fmt(coord_summary.get('low_indicator_relationships', levels.get('low', 0)))}</div><div class="label">Low indicators</div></div>
  </div>
  <section class="panel">
    <p><b>Posts loaded by coordination engine:</b> {fmt(coord_summary.get('posts_loaded'))}</p>
    <p><b>Cross-account evidence pairs:</b> {fmt(coord_summary.get('cross_account_evidence_pairs'))}</p>
    <p><b>SimHash-similar pairs:</b> {fmt(coord_summary.get('cross_account_simhash_similar_pairs'))}</p>
    <p><b>Graph:</b> {fmt(len(graph.get('nodes', [])))} account nodes and {fmt(len(graph.get('edges', [])))} evidence edges.</p>
  </section>
  <h3>Highest-scoring account relationships</h3>
  <div class="table-wrap"><table>
    <tr><th>Account A</th><th>Account B</th><th>Score</th><th>Indicator</th><th>Similar post pairs</th><th>Temporal pairs</th><th>Shared hashtags</th><th>Shared URLs</th><th>Evidence details</th></tr>
    {account_pair_table(pairs[:30])}
  </table></div>

  <h2>8. Classified posts</h2>
  {('<section class="panel warning"><b>Per-post classification detail not available:</b> The current narrative detector export provides cluster summaries and post IDs, but not the full per-post classification records expected by this section. See the investigation narrative CSV for the exported post-level results.</section>' if not classified_posts else '')}
  <input id="postSearch" placeholder="Search posts, accounts, platforms or narratives..." oninput="filterTable('postSearch','postTable')">
  <div class="table-wrap"><table id="postTable">
    <tr><th>Published</th><th>Platform</th><th>Account</th><th>Narrative</th><th>Text</th><th>Review?</th><th>Link</th><th>Evidence</th></tr>
    {''.join(post_rows)}
  </table></div>

  <h2>9. Limitations and interpretation</h2>
  <section class="panel warning">
    <ul>
      <li>Narrative classification is model-assisted and requires analyst validation. The unseen holdout evaluation achieved an F1 score of approximately 59.46%; do not interpret category counts as verified facts.</li>
      <li>{(fmt(review_count) + " posts were flagged for analyst review in this investigation, based on the available narrative analysis export.") if review_count is not None else "The current narrative detector export does not report a posts-needing-review metric."}</li>
      <li>Coordination scores are experimental indicators. Evaluation on the available synthetic ground truth showed low precision and recall.</li>
      <li>Earliest observed posts only reflect the collected dataset and collection window; they do not establish the original source.</li>
      <li>Basic account activity is derived from this investigation. Account creation-time correlation, profile-photo reuse and amplification analysis are not established here.</li>
      <li>Telegram collection used live public sources; X and YouTube records in this project are synthetic. This report does not establish live collection coverage for X or YouTube.</li>
      <li>Media references may be present in collected posts, but this report does not download or render the underlying images and videos.</li>
    </ul>
  </section>

  <footer>
    SocialWatch Â· Investigation {INVESTIGATION_ID} Â· Generated {esc(generated_at)}.
    Use this report as an analyst-support artifact, not as an automated determination of misinformation or coordinated activity.
  </footer>
</main>
<script>
function filterTable(inputId, tableId) {{
  const query = document.getElementById(inputId).value.toLowerCase();
  const table = document.getElementById(tableId);
  const rows = table.querySelectorAll("tr");
  rows.forEach((row, index) => {{
    if (index === 0) return;
    row.style.display = row.innerText.toLowerCase().includes(query) ? "" : "none";
  }});
}}
</script>
</body>
</html>
"""

EXPORT.mkdir(parents=True, exist_ok=True)
topic_slug = re.sub(r"[^A-Za-z0-9]+", "_", str(investigation["topic"])).strip("_")
topic_slug = topic_slug[:70] or "Investigation"
output = EXPORT / f"{topic_slug}_Investigation_{INVESTIGATION_ID}_Report.html"
output.write_text(html_doc, encoding="utf-8")

print("\nHTML REPORT GENERATED")
print("Database:", DB)
print("Investigation ID:", INVESTIGATION_ID)
print("Path:", output.resolve())
print("Posts:", total_posts)
print("Accounts:", total_accounts)
print("Narrative assignments:", total_narrative_assignments)
print("Coordination relationships:", len(pairs))
print("File size:", output.stat().st_size, "bytes")
