"""
SocialWatch - Account Intelligence

Builds investigation-specific account profiles from the existing SQLite
accounts, posts and investigation_posts tables.

Features:
- Account profile and metadata
- Posting activity and daily frequency
- Engagement summaries
- Common keywords and hashtags
- Repeated-content indicators
- Posting-burst indicators
- JSON and CSV exports

Run from the SocialWatch project root:
    python -m processing.account_intelligence --investigation-id 27

Optional:
    python -m processing.account_intelligence --investigation-id 27 \
        --burst-window-minutes 60 --burst-post-count 5

Notes:
- Analysis is scoped to posts linked to the selected investigation.
- Missing metrics remain null/unknown where appropriate; they are not
  interpreted as proof of inactivity.
- Burst and repetition indicators are investigative leads, not proof of
  coordination or malicious intent.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.db import get_connection


BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"

# Common English function words are omitted from keyword summaries.
# This is intentionally lightweight and dependency-free.
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by",
    "can", "could", "did", "do", "does", "for", "from", "had", "has",
    "have", "he", "her", "here", "hers", "him", "his", "how", "i",
    "if", "in", "into", "is", "it", "its", "just", "may", "me", "might",
    "more", "most", "my", "no", "not", "of", "on", "or", "our", "out",
    "over", "she", "should", "so", "some", "such", "than", "that",
    "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "to", "too", "under", "up", "us", "was", "we", "were",
    "what", "when", "where", "which", "who", "why", "will", "with",
    "would", "you", "your",
}

WORD_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
HASHTAG_RE = re.compile(r"(?<!\w)#([\w]+)", flags=re.UNICODE)


def _parse_datetime(value: Any) -> datetime | None:
    """Parse common ISO timestamps, including a trailing Z."""
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        # Accommodate date-only values.
        try:
            parsed = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return None

    # Convert aware timestamps to UTC and make them naive for consistent
    # comparisons with date-only/naive timestamps in the existing database.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)

    return parsed


def _normalise_text(value: str) -> str:
    """Normalise text for exact repeated-content comparison."""
    value = unicodedata.normalize("NFKC", value or "").casefold()
    value = re.sub(r"https?://\S+|www\.\S+", " ", value)
    value = re.sub(r"@\w+", " ", value)
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _extract_terms(text: str) -> list[str]:
    terms = []
    for token in WORD_RE.findall((text or "").casefold()):
        if len(token) > 2 and token not in STOP_WORDS and not token.isdigit():
            terms.append(token)
    return terms


def _safe_int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _mean(values: list[int]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _json_object(value: Any) -> dict:
    if not value:
        return {}
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _account_age_days(created_at: Any, reference_at: datetime | None) -> int | None:
    created = _parse_datetime(created_at)
    if created is None or reference_at is None:
        return None
    return max(0, (reference_at.date() - created.date()).days)


def _load_investigation_posts(investigation_id: int) -> tuple[dict, list[dict]]:
    """Load investigation and its linked posts, including account details."""
    connection = get_connection()
    try:
        investigation = connection.execute(
            """
            SELECT investigation_id, topic, start_date, end_date,
                   platforms, status, created_at
            FROM investigations
            WHERE investigation_id = ?
            """,
            (investigation_id,),
        ).fetchone()

        if investigation is None:
            raise ValueError(f"Investigation {investigation_id} was not found.")

        rows = connection.execute(
            """
            SELECT
                p.post_id,
                p.platform,
                p.external_post_id,
                p.account_id,
                p.username AS post_username,
                p.text,
                p.published_at,
                p.url,
                p.likes,
                p.shares,
                p.views,
                p.comments,
                p.media_type,
                p.language,
                p.source_type AS post_source_type,
                p.raw_metadata_json,
                a.external_account_id,
                a.username AS account_username,
                a.display_name,
                a.account_created_at,
                a.profile_image_url,
                a.followers,
                a.source_type AS account_source_type,
                a.metadata_json
            FROM investigation_posts ip
            JOIN posts p
              ON p.post_id = ip.post_id
            LEFT JOIN accounts a
              ON a.account_id = p.account_id
            WHERE ip.investigation_id = ?
            ORDER BY p.published_at, p.post_id
            """,
            (investigation_id,),
        ).fetchall()

        return dict(investigation), [dict(row) for row in rows]
    finally:
        connection.close()


def _account_key(row: dict) -> tuple:
    """Stable grouping key; retain account-less posts as separate groups."""
    if row.get("account_id") is not None:
        return ("account_id", row["account_id"])
    return (
        "unresolved",
        row.get("platform"),
        row.get("post_username") or "unknown",
    )


def _analyse_account(
    key: tuple,
    rows: list[dict],
    burst_window_minutes: int,
    burst_post_count: int,
    top_n: int,
) -> dict:
    rows = sorted(
        rows,
        key=lambda row: (
            _parse_datetime(row.get("published_at")) or datetime.min,
            row.get("post_id") or 0,
        ),
    )

    first_row = rows[0] if rows else {}
    metadata = _json_object(first_row.get("metadata_json"))

    timestamps = [
        parsed for parsed in
        (_parse_datetime(row.get("published_at")) for row in rows)
        if parsed is not None
    ]

    valid_days = sorted({timestamp.date().isoformat() for timestamp in timestamps})
    total_posts = len(rows)

    likes = [_safe_int(row.get("likes")) for row in rows]
    shares = [_safe_int(row.get("shares")) for row in rows]
    comments = [_safe_int(row.get("comments")) for row in rows]
    views = [_safe_int(row.get("views")) for row in rows]

    terms = Counter()
    hashtags = Counter()
    repeated = defaultdict(list)
    daily_counts = Counter()
    parsed_post_times = []

    for row in rows:
        text = row.get("text") or ""
        terms.update(_extract_terms(text))

        for tag in HASHTAG_RE.findall(text):
            hashtags[tag.casefold()] += 1

        normalised = _normalise_text(text)
        if normalised:
            repeated[normalised].append({
                "post_id": row.get("post_id"),
                "external_post_id": row.get("external_post_id"),
                "published_at": row.get("published_at"),
            })

        timestamp = _parse_datetime(row.get("published_at"))
        if timestamp:
            daily_counts[timestamp.date().isoformat()] += 1
            parsed_post_times.append((timestamp, row))

    repeated_groups = [
        {
            "normalised_text": text[:240],
            "occurrences": len(items),
            "post_ids": [item["post_id"] for item in items],
            "published_at": [item["published_at"] for item in items],
        }
        for text, items in repeated.items()
        if len(items) > 1
    ]
    repeated_groups.sort(key=lambda item: item["occurrences"], reverse=True)

    # Sliding-window burst detection. Each window reports a burst when at
    # least burst_post_count posts fall within burst_window_minutes.
    burst_events = []
    left = 0
    for right, (right_time, _) in enumerate(parsed_post_times):
        while (
            left <= right
            and (right_time - parsed_post_times[left][0]).total_seconds()
            > burst_window_minutes * 60
        ):
            left += 1

        count = right - left + 1
        if count >= burst_post_count:
            start_time = parsed_post_times[left][0]
            # Avoid emitting every overlapping window: emit only when the
            # window's right edge advances to a new burst endpoint.
            if not burst_events or burst_events[-1]["end"] != right_time.isoformat():
                burst_events.append({
                    "start": start_time.isoformat(sep=" "),
                    "end": right_time.isoformat(sep=" "),
                    "post_count": count,
                    "window_minutes": burst_window_minutes,
                })

    # Avoid counting overlapping burst windows as independent incidents.
    compact_bursts = []
    for event in burst_events:
        if compact_bursts:
            previous_end = _parse_datetime(compact_bursts[-1]["end"])
            current_start = _parse_datetime(event["start"])
            if previous_end and current_start and current_start <= previous_end:
                compact_bursts[-1]["end"] = event["end"]
                compact_bursts[-1]["post_count"] = max(
                    compact_bursts[-1]["post_count"], event["post_count"]
                )
                continue
        compact_bursts.append(event)

    platform = first_row.get("platform")
    account_created_at = first_row.get("account_created_at")
    reference_at = max(timestamps) if timestamps else None

    account_id = first_row.get("account_id")
    if account_id is None and key[0] == "account_id":
        account_id = key[1]

    nonzero_views = [value for value in views if value > 0]
    nonzero_followers = first_row.get("followers")
    followers = (
        _safe_int(nonzero_followers)
        if nonzero_followers is not None
        else None
    )

    return {
        "account_id": account_id,
        "platform": platform,
        "external_account_id": first_row.get("external_account_id"),
        "username": (
            first_row.get("account_username")
            or first_row.get("post_username")
        ),
        "display_name": first_row.get("display_name"),
        "account_source_type": first_row.get("account_source_type"),
        "account_created_at": account_created_at,
        "account_age_days_at_last_observation": _account_age_days(
            account_created_at, reference_at
        ),
        "profile_image_url": first_row.get("profile_image_url"),
        "followers": followers,
        "account_metadata": metadata,
        "total_posts": total_posts,
        "first_observed_activity": (
            min(timestamps).isoformat(sep=" ") if timestamps else None
        ),
        "last_observed_activity": (
            max(timestamps).isoformat(sep=" ") if timestamps else None
        ),
        "active_days": len(valid_days),
        "average_posts_per_active_day": (
            round(total_posts / len(valid_days), 2) if valid_days else None
        ),
        "daily_post_counts": dict(sorted(daily_counts.items())),
        "engagement": {
            "total_likes": sum(likes),
            "average_likes_per_post": _mean(likes),
            "total_shares": sum(shares),
            "average_shares_per_post": _mean(shares),
            "total_comments": sum(comments),
            "average_comments_per_post": _mean(comments),
            "total_views": sum(views),
            "average_views_per_post": _mean(views),
            "posts_with_view_data": len(nonzero_views),
        },
        "top_keywords": [
            {"term": term, "count": count}
            for term, count in terms.most_common(top_n)
        ],
        "top_hashtags": [
            {"hashtag": tag, "count": count}
            for tag, count in hashtags.most_common(top_n)
        ],
        "languages": dict(Counter(
            (row.get("language") or "unknown") for row in rows
        )),
        "media_types": dict(Counter(
            (row.get("media_type") or "none") for row in rows
        )),
        "repeated_content": {
            "repeated_text_group_count": len(repeated_groups),
            "posts_in_repeated_groups": sum(
                group["occurrences"] for group in repeated_groups
            ),
            "groups": repeated_groups[:top_n],
        },
        "posting_bursts": {
            "window_minutes": burst_window_minutes,
            "minimum_posts": burst_post_count,
            "burst_event_count": len(compact_bursts),
            "events": compact_bursts,
        },
        "observations": _build_observations(
            total_posts=total_posts,
            active_days=len(valid_days),
            repeated_group_count=len(repeated_groups),
            burst_count=len(compact_bursts),
            followers=followers,
        ),
    }


def _build_observations(
    total_posts: int,
    active_days: int,
    repeated_group_count: int,
    burst_count: int,
    followers: int | None,
) -> list[str]:
    """Return neutral, explainable observations; never label intent."""
    observations = []

    if total_posts == 0:
        observations.append("No posts were linked to this account in the investigation.")
    elif active_days == 1 and total_posts > 1:
        observations.append("All observed posts occurred on one calendar day.")

    if repeated_group_count:
        observations.append(
            f"Repeated text was observed in {repeated_group_count} content group(s)."
        )

    if burst_count:
        observations.append(
            f"{burst_count} posting-burst window(s) met the configured threshold."
        )

    if followers is None:
        observations.append("Follower count is unavailable.")
    elif followers == 0:
        observations.append("Follower count is recorded as zero; verify source coverage.")

    if not observations:
        observations.append("No configured activity indicator was triggered.")

    return observations


def analyse_investigation(
    investigation_id: int,
    burst_window_minutes: int = 60,
    burst_post_count: int = 5,
    top_n: int = 10,
) -> dict:
    """Generate Account Intelligence for one investigation."""
    if not isinstance(investigation_id, int) or investigation_id <= 0:
        raise ValueError("Investigation ID must be a positive integer.")
    if burst_window_minutes <= 0:
        raise ValueError("Burst window must be greater than zero.")
    if burst_post_count < 2:
        raise ValueError("Burst post count must be at least 2.")
    if top_n <= 0:
        raise ValueError("Top N must be greater than zero.")

    investigation, posts = _load_investigation_posts(investigation_id)

    grouped = defaultdict(list)
    for row in posts:
        grouped[_account_key(row)].append(row)

    profiles = [
        _analyse_account(
            key,
            rows,
            burst_window_minutes=burst_window_minutes,
            burst_post_count=burst_post_count,
            top_n=top_n,
        )
        for key, rows in grouped.items()
    ]

    profiles.sort(
        key=lambda profile: (
            profile.get("total_posts", 0),
            profile.get("username") or "",
        ),
        reverse=True,
    )

    return {
        "module": "SocialWatch Account Intelligence",
        "module_version": "1.0",
        "investigation": investigation,
        "analysis_parameters": {
            "burst_window_minutes": burst_window_minutes,
            "burst_post_count": burst_post_count,
            "top_n": top_n,
        },
        "summary": {
            "accounts_analysed": len(profiles),
            "posts_analysed": len(posts),
            "platforms": sorted({
                profile["platform"]
                for profile in profiles
                if profile.get("platform")
            }),
            "accounts_with_repeated_content": sum(
                1 for profile in profiles
                if profile["repeated_content"]["repeated_text_group_count"] > 0
            ),
            "accounts_with_posting_bursts": sum(
                1 for profile in profiles
                if profile["posting_bursts"]["burst_event_count"] > 0
            ),
        },
        "accounts": profiles,
        "limitations": [
            "Metrics describe posts linked to this investigation only.",
            "Missing or zero engagement values may reflect unavailable platform data.",
            "Posting bursts and repeated text are indicators for review, not proof of coordination.",
            "Keyword extraction is frequency-based and is not semantic narrative classification.",
            "Account age is calculated only when a valid account creation date is available.",
        ],
    }


def export_results(result: dict, investigation_id: int) -> tuple[Path, Path]:
    """Write JSON and flat account-summary CSV exports."""
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = EXPORT_DIR / f"account_intelligence_investigation_{investigation_id}.json"
    csv_path = EXPORT_DIR / f"account_intelligence_investigation_{investigation_id}.csv"

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2, default=str)

    fieldnames = [
        "account_id",
        "platform",
        "external_account_id",
        "username",
        "display_name",
        "followers",
        "account_created_at",
        "account_age_days_at_last_observation",
        "total_posts",
        "first_observed_activity",
        "last_observed_activity",
        "active_days",
        "average_posts_per_active_day",
        "total_likes",
        "average_likes_per_post",
        "total_shares",
        "average_shares_per_post",
        "total_comments",
        "average_comments_per_post",
        "total_views",
        "average_views_per_post",
        "repeated_text_group_count",
        "posting_burst_event_count",
        "top_keywords",
        "top_hashtags",
        "observations",
    ]

    with csv_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for account in result["accounts"]:
            engagement = account["engagement"]
            row = {
                key: account.get(key)
                for key in fieldnames
            }
            row.update({
                "total_likes": engagement["total_likes"],
                "average_likes_per_post": engagement["average_likes_per_post"],
                "total_shares": engagement["total_shares"],
                "average_shares_per_post": engagement["average_shares_per_post"],
                "total_comments": engagement["total_comments"],
                "average_comments_per_post": engagement["average_comments_per_post"],
                "total_views": engagement["total_views"],
                "average_views_per_post": engagement["average_views_per_post"],
                "repeated_text_group_count":
                    account["repeated_content"]["repeated_text_group_count"],
                "posting_burst_event_count":
                    account["posting_bursts"]["burst_event_count"],
                "top_keywords": ", ".join(
                    item["term"] for item in account["top_keywords"]
                ),
                "top_hashtags": ", ".join(
                    item["hashtag"] for item in account["top_hashtags"]
                ),
                "observations": " | ".join(account["observations"]),
            })
            writer.writerow(row)

    return json_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate Account Intelligence for a SocialWatch investigation."
    )
    parser.add_argument(
        "--investigation-id",
        type=int,
        required=True,
        help="Existing SocialWatch investigation ID.",
    )
    parser.add_argument(
        "--burst-window-minutes",
        type=int,
        default=60,
        help="Time window for posting-burst analysis (default: 60).",
    )
    parser.add_argument(
        "--burst-post-count",
        type=int,
        default=5,
        help="Minimum posts in a burst window (default: 5).",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=10,
        help="Number of top keywords, hashtags and repeated groups to retain.",
    )
    args = parser.parse_args()

    try:
        result = analyse_investigation(
            investigation_id=args.investigation_id,
            burst_window_minutes=args.burst_window_minutes,
            burst_post_count=args.burst_post_count,
            top_n=args.top_n,
        )
        json_path, csv_path = export_results(
            result, args.investigation_id
        )

        print("\nSOCIALWATCH ACCOUNT INTELLIGENCE")
        print("=" * 42)
        print(f"Investigation ID : {args.investigation_id}")
        print(f"Topic            : {result['investigation']['topic']}")
        print(f"Accounts analysed: {result['summary']['accounts_analysed']}")
        print(f"Posts analysed   : {result['summary']['posts_analysed']}")
        print(f"Platforms        : {', '.join(result['summary']['platforms']) or 'None'}")
        print(
            "Repeated content: "
            f"{result['summary']['accounts_with_repeated_content']} account(s)"
        )
        print(
            "Posting bursts  : "
            f"{result['summary']['accounts_with_posting_bursts']} account(s)"
        )
        print("\nTop accounts by observed post count:")
        for profile in result["accounts"][:10]:
            username = profile.get("username") or "unknown"
            username_display = (
                username if username.startswith("@") else f"@{username}"
            )
            print(
                f"- {profile.get('platform')} | {username_display} | "
                f"posts={profile['total_posts']} | "
                f"followers={profile.get('followers')}"
            )

        print("\nExports created:")
        print(f"JSON: {json_path}")
        print(f"CSV : {csv_path}")
        return 0

    except (ValueError, OSError) as error:
        print(f"Account Intelligence error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
