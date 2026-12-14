
"""
SocialWatch - Organisation Investigation Module

Features:
1. Search for any organisation.
2. Support organisation aliases and keywords.
3. Filter by date range and social media platform.
4. Search previously collected posts in SQLite.
5. Create a separate investigation for matching posts.
6. Export investigation results to JSON and CSV.

Important:
This version searches existing database records.
Live social media API collection will be implemented separately.
"""

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

from database.db import get_connection, initialize_db


BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"


def parse_list(value):
    """Convert comma-separated input into unique search terms."""

    if not value:
        return []

    return list(dict.fromkeys(
        item.strip()
        for item in value.split(",")
        if item.strip()
    ))


def validate_dates(start_date, end_date):
    """Validate investigation date range."""

    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Dates must use YYYY-MM-DD format.")

    if start > end:
        raise ValueError("Start date cannot be after end date.")


def get_search_terms(organisation, aliases, keywords):
    """Build a deduplicated list of organisation search terms."""

    terms = [organisation] + aliases + keywords

    unique_terms = []
    seen = set()

    for term in terms:
        normalised = term.casefold()

        if normalised not in seen:
            unique_terms.append(term)
            seen.add(normalised)

    return unique_terms


def fetch_candidate_posts(start_date, end_date, platforms):
    """Retrieve candidate posts within the selected date range."""

    query = """
        SELECT
            p.post_id,
            p.external_post_id,
            p.investigation_id,
            p.platform,
            p.account_id,
            p.username,
            p.text,
            p.published_at,
            p.url,
            p.likes,
            p.shares,
            p.views,
            p.comments,
            p.media_type,
            p.media_urls_json,
            p.language,
            p.source_type,
            p.collected_at,
            p.raw_metadata_json
        FROM posts p
        WHERE date(p.published_at) >= ?
          AND date(p.published_at) <= ?
    """

    parameters = [start_date, end_date]

    if platforms:
        placeholders = ",".join("?" for _ in platforms)

        query += f" AND LOWER(p.platform) IN ({placeholders})"

        parameters.extend(
            platform.casefold() for platform in platforms
        )

    query += " ORDER BY p.published_at ASC"

    with get_connection() as connection:
        rows = connection.execute(
            query,
            parameters
        ).fetchall()

    return [dict(row) for row in rows]


def match_posts(posts, search_terms):
    """Find posts containing one or more search terms."""

    matched_posts = []

    for post in posts:

        post_text = (post["text"] or "").casefold()

        matched_terms = [
            term for term in search_terms
            if term.casefold() in post_text
        ]

        if matched_terms:
            post["matched_terms"] = matched_terms
            matched_posts.append(post)

    return matched_posts


def remove_duplicate_posts(posts):
    """Deduplicate repeated platform posts."""

    unique_posts = {}
    for post in posts:

        external_id = post["external_post_id"]

        if external_id:
            key = (post["platform"], external_id)
        else:
            key = ("database", post["post_id"])

        if key not in unique_posts:
            unique_posts[key] = post

    return list(unique_posts.values())


def create_investigation(
    organisation,
    start_date,
    end_date,
    platforms,
    matched_posts
):
    """Create a new investigation and copy matching records."""

    platforms_json = json.dumps(platforms)

    with get_connection() as connection:

        cursor = connection.execute(
            """
            INSERT INTO investigations
            (
                topic,
                start_date,
                end_date,
                platforms,
                status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                organisation,
                start_date,
                end_date,
                platforms_json,
                "completed"
            )
        )

        investigation_id = cursor.lastrowid

        for post in matched_posts:

            connection.execute(
                """
                INSERT INTO posts
                (
                    investigation_id,
                    platform,
                    external_post_id,
                    account_id,
                    username,
                    text,
                    published_at,
                    url,
                    likes,
                    shares,
                    views,
                    comments,
                    media_type,
                    media_urls_json,
                    language,
                    source_type,
                    collected_at,
                    raw_metadata_json
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    investigation_id,
                    post["platform"],
                    post["external_post_id"],
                    post["account_id"],
                    post["username"],
                    post["text"],
                    post["published_at"],
                    post["url"],
                    post["likes"],
                    post["shares"],
                    post["views"],
                    post["comments"],
                    post["media_type"],
                    post["media_urls_json"],
                    post["language"],
                    post["source_type"],
                    post["collected_at"],
                    post["raw_metadata_json"]
                )
            )

    return investigation_id


def export_investigation(
    investigation_id,
    organisation,
    search_terms,
    matched_posts
):
    """Export investigation results into JSON and CSV."""

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = EXPORT_DIR / (
        f"organisation_investigation_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"organisation_investigation_{investigation_id}.csv"
    )

    platforms_found = sorted({
        post["platform"] for post in matched_posts
    })

    output = {
        "investigation_id": investigation_id,
        "organisation": organisation,
        "search_terms": search_terms,
        "total_matching_posts": len(matched_posts),
        "platforms_found": platforms_found,
        "source_types": sorted({
            post["source_type"] for post in matched_posts
        }),
        "posts": matched_posts
    }

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    fieldnames = [
        "external_post_id",
        "platform",
        "username",
        "text",
        "published_at",
        "url",
        "likes",
        "shares",
        "views",
        "comments",
        "source_type",
        "matched_terms"
    ]

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore"
        )

        writer.writeheader()

        for post in matched_posts:

            row = post.copy()

            row["matched_terms"] = ", ".join(
                post["matched_terms"]
            )

            writer.writerow(row)

    return json_path, csv_path


def run_organisation_search(
    organisation,
    aliases,
    keywords,
    start_date,
    end_date,
    platforms
):
    """Execute an organisation-focused investigation."""

    print("\nSOCIALWATCH - ORGANISATION INVESTIGATION")
    print("----------------------------------------")

    validate_dates(start_date, end_date)

    if not organisation.strip():
        raise ValueError("Organisation name cannot be empty.")

    search_terms = get_search_terms(
        organisation,
        aliases,
        keywords
    )

    initialize_db()

    print("Organisation:", organisation)
    print("Search terms:", ", ".join(search_terms))
    print("Start date:", start_date)
    print("End date:", end_date)

    if platforms:
        print("Platforms:", ", ".join(platforms))
    else:
        print("Platforms: All available platforms")

    # Retrieve candidate posts.
    candidate_posts = fetch_candidate_posts(
        start_date,
        end_date,
        platforms
    )

    print("\nCandidate posts retrieved:", len(candidate_posts))

    # Match posts against organisation names and keywords.
    matched_posts = match_posts(
        candidate_posts,
        search_terms
    )

    # Remove duplicate source records.
    matched_posts = remove_duplicate_posts(matched_posts)

    print("Matching posts found:", len(matched_posts))

    if not matched_posts:
        print("\nNo matching posts were found.")
        print("Try additional aliases or keywords.")
        return

    # Create a separate investigation.
    investigation_id = create_investigation(
        organisation,
        start_date,
        end_date,
        platforms,
        matched_posts
    )

    # Export results.
    json_path, csv_path = export_investigation(
        investigation_id,
        organisation,
        search_terms,
        matched_posts
    )

    print("\nINVESTIGATION SUMMARY")
    print("---------------------")
    print("Investigation ID:", investigation_id)
    print("Organisation:", organisation)
    print("Matching posts:", len(matched_posts))
    print(
        "Platforms found:",
        ", ".join(sorted({
            post["platform"] for post in matched_posts
        }))
    )

    print("\nPOST PREVIEW")
    print("------------")

    for post in matched_posts[:5]:

        print("\nPlatform:", post["platform"])
        print("Username:", post["username"])
        print("Date:", post["published_at"])
        print("Text:", post["text"])
        print("Matched terms:", ", ".join(post["matched_terms"]))
        print("URL:", post["url"])
        print("Source:", post["source_type"])

    print("\nEXPORTS")
    print("-------")
    print("JSON:", json_path)
    print("CSV:", csv_path)

    print("\nOrganisation investigation completed!")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch Organisation Investigation"
    )

    parser.add_argument(
        "--org",
        required=True,
        help="Organisation name"
    )

    parser.add_argument(
        "--aliases",
        default="",
        help="Comma-separated organisation aliases"
    )

    parser.add_argument(
        "--keywords",
        default="",
        help="Comma-separated monitoring keywords"
    )

    parser.add_argument(
        "--start-date",
        required=True,
        help="Start date in YYYY-MM-DD format"
    )

    parser.add_argument(
        "--end-date",
        required=True,
        help="End date in YYYY-MM-DD format"
    )

    parser.add_argument(
        "--platforms",
        default="",
        help="Comma-separated platforms"
    )

    args = parser.parse_args()

    try:
        run_organisation_search(
            organisation=args.org,
            aliases=parse_list(args.aliases),
            keywords=parse_list(args.keywords),
            start_date=args.start_date,
            end_date=args.end_date,
            platforms=parse_list(args.platforms)
        )

    except (ValueError, FileNotFoundError) as error:
        parser.error(str(error))
