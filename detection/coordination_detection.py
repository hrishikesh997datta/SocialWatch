
"""
SocialWatch - Coordinated Activity Detection Engine

Purpose:
1. Retrieve posts and account metadata from SQLite.
2. Identify similar posts published within a short time window.
3. Build an account relationship graph.
4. Identify groups of potentially coordinated accounts.
5. Calculate explainable coordination scores.
6. Export results to JSON and CSV.

IMPORTANT:
A coordination score is an investigative signal, not proof
that accounts are bots or controlled by the same actor.
"""

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import networkx as nx
import numpy as np

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from database.db import get_connection


BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"


def fetch_posts(investigation_id):
    """Retrieve posts together with their account metadata."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                p.post_id,
                p.external_post_id,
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
                a.account_created_at,
                a.followers
            FROM posts p
            LEFT JOIN accounts a
                ON p.account_id = a.account_id
            WHERE p.investigation_id = ?
            ORDER BY p.published_at
            """,
            (investigation_id,)
        ).fetchall()

    return [dict(row) for row in rows]


def parse_timestamp(value):
    """Convert ISO timestamp into a datetime object."""

    timestamp = datetime.fromisoformat(value)

    if timestamp.tzinfo is None:
        from datetime import timezone
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp


def calculate_creation_similarity(account_a, account_b):
    """
    Return a creation-date similarity signal.

    Accounts created within seven days receive a stronger signal.
    Missing creation dates produce no signal.
    """

    date_a = account_a.get("account_created_at")
    date_b = account_b.get("account_created_at")

    if not date_a or not date_b:
        return None

    try:
        created_a = datetime.fromisoformat(date_a).date()
        created_b = datetime.fromisoformat(date_b).date()

        difference = abs((created_a - created_b).days)

        return max(0.0, 1.0 - difference / 7.0)

    except (ValueError, TypeError):
        return None


def detect_account_relationships(
    posts,
    similarity_threshold=0.30,
    time_window_minutes=15
):
    """
    Detect suspicious relationships between accounts.

    An account relationship is created when:
    - Accounts are different.
    - Posts are within the configured time window.
    - Text similarity meets the configured threshold.

    Account creation similarity and cross-platform activity
    are supporting signals, not standalone proof.
    """

    if len(posts) < 2:
        return [], []

    texts = [post["text"] or "" for post in posts]

    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True
    )

    tfidf_matrix = vectorizer.fit_transform(texts)

    similarity_matrix = cosine_similarity(tfidf_matrix)

    graph = nx.Graph()

    accounts = {}

    for post in posts:
        account_id = post["account_id"]

        if account_id is None:
            continue

        accounts[account_id] = {
            "account_id": account_id,
            "username": post["username"],
            "platform": post["platform"],
            "account_created_at": post["account_created_at"],
            "followers": post["followers"]
        }

        graph.add_node(account_id)

    relationship_evidence = defaultdict(list)

    timestamps = [
        parse_timestamp(post["published_at"])
        for post in posts
    ]

    # Compare every pair of posts.
    for i in range(len(posts)):

        post_a = posts[i]
        account_a = post_a["account_id"]

        if account_a is None:
            continue

        for j in range(i + 1, len(posts)):

            post_b = posts[j]
            account_b = post_b["account_id"]

            if account_b is None or account_a == account_b:
                continue

            # Check time difference.
            time_difference = abs(
                (timestamps[i] - timestamps[j]).total_seconds()
            ) / 60.0

            if time_difference > time_window_minutes:
                continue

            # Check textual similarity.
            text_similarity = float(similarity_matrix[i, j])

            if text_similarity < similarity_threshold:
                continue

            # Temporal proximity score:
            # Closer posts receive a higher score.
            temporal_score = max(
                0.0,
                1.0 - time_difference / time_window_minutes
            )

            # Account creation-date similarity.
            creation_score = calculate_creation_similarity(
                accounts[account_a],
                accounts[account_b]
            )

            # Check whether posts originated from different platforms.
            cross_platform = (
                post_a["platform"] != post_b["platform"]
            )

            # Calculate explainable relationship score.
            # Missing creation-date information is excluded
            # and the remaining weights are normalized.
            weighted_score = (
                0.65 * text_similarity
                + 0.25 * temporal_score
                + 0.10 * float(cross_platform)
            )

            evidence = {
                "account_a": account_a,
                "account_b": account_b,
                "username_a": post_a["username"],
                "username_b": post_b["username"],
                "platform_a": post_a["platform"],
                "platform_b": post_b["platform"],
                "post_a": post_a["external_post_id"],
                "post_b": post_b["external_post_id"],
                "text_similarity": round(text_similarity, 3),
                "time_difference_minutes": round(time_difference, 2),
                "temporal_score": round(temporal_score, 3),
                "creation_date_similarity": (
                    round(creation_score, 3)
                    if creation_score is not None else None
                ),
                "cross_platform": cross_platform,
                "relationship_score": round(weighted_score, 3)
            }

            relationship_evidence[
                tuple(sorted((account_a, account_b)))
            ].append(evidence)

    # Create graph edges from detected relationships.
    relationships = []

    for account_pair, evidence_list in relationship_evidence.items():

        best_evidence = max(
            evidence_list,
            key=lambda item: item["relationship_score"]
        )

        graph.add_edge(
            account_pair[0],
            account_pair[1],
            weight=best_evidence["relationship_score"]
        )

        relationships.append({
            "account_a": account_pair[0],
            "account_b": account_pair[1],
            "matched_post_pairs": len(evidence_list),
            "best_evidence": best_evidence,
            "all_evidence": evidence_list
        })

    return list(nx.connected_components(graph)), relationships


def build_coordination_report(posts, components, relationships):
    """Build explainable coordination group summaries."""

    report = []

    for group_number, component in enumerate(
        components, start=1
    ):

        if len(component) < 2:
            continue

        group_id = f"COORD-{group_number:03d}"

        member_accounts = sorted(component)

        group_relationships = [
            relationship
            for relationship in relationships
            if relationship["account_a"] in component
            and relationship["account_b"] in component
        ]

        group_posts = [
            post for post in posts
            if post["account_id"] in component
        ]

        platforms = sorted({
            post["platform"] for post in group_posts
        })

        usernames = sorted({
            post["username"] for post in group_posts
        })

        average_score = sum(
            relationship["best_evidence"]["relationship_score"]
            for relationship in group_relationships
        ) / len(group_relationships)

        # Explain the reasons behind the detected group.
        reasons = []

        if any(
            relationship["best_evidence"]["text_similarity"] >= 0.70
            for relationship in group_relationships
        ):
            reasons.append("High textual similarity between accounts")

        if any(
            relationship["best_evidence"]["time_difference_minutes"] <= 5
            for relationship in group_relationships
        ):
            reasons.append("Posts published within five minutes")

        if any(
            relationship["best_evidence"]["cross_platform"]
            for relationship in group_relationships
        ):
            reasons.append("Similar activity observed across platforms")

        if not reasons:
            reasons.append(
                "Accounts exhibit similar content and temporal behaviour"
            )

        group_report = {
            "coordination_group_id": group_id,
            "account_count": len(member_accounts),
            "post_count": len(group_posts),
            "platforms": platforms,
            "usernames": usernames,
            "account_ids": member_accounts,
            "average_coordination_score": round(average_score, 3),
            "evidence_reasons": reasons,
            "relationships": group_relationships
        }

        report.append(group_report)

    return report


def export_results(
    investigation_id,
    report,
    relationships,
    total_accounts
):
    """Export coordination results into JSON and CSV."""

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = EXPORT_DIR / (
        f"coordination_investigation_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"coordination_investigation_{investigation_id}.csv"
    )

    output = {
        "investigation_id": investigation_id,
        "total_accounts_analysed": total_accounts,
        "coordination_groups_found": len(report),
        "account_relationships_found": len(relationships),
        "method": (
            "TF-IDF + cosine similarity + temporal analysis + "
            "account relationship graph"
        ),
        "coordination_groups": report
    }

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4, ensure_ascii=False)

    fieldnames = [
        "account_a",
        "account_b",
        "username_a",
        "username_b",
        "platform_a",
        "platform_b",
        "post_a",
        "post_b",
        "text_similarity",
        "time_difference_minutes",
        "temporal_score",
        "creation_date_similarity",
        "cross_platform",
        "relationship_score"
    ]

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()

        for relationship in relationships:
            for evidence in relationship["all_evidence"]:
                writer.writerow(evidence)

    return json_path, csv_path


def run_coordination_detection(
    investigation_id,
    similarity_threshold=0.30,
    time_window_minutes=15
):

    print("\nSOCIALWATCH - COORDINATED ACTIVITY DETECTION")
    print("--------------------------------------------")

    posts = fetch_posts(investigation_id)

    if not posts:
        print("No posts found for this investigation.")
        return

    total_accounts = len({
        post["account_id"]
        for post in posts
        if post["account_id"] is not None
    })

    print("Posts retrieved:", len(posts))
    print("Accounts analysed:", total_accounts)
    print("Text similarity threshold:", similarity_threshold)
    print("Time window (minutes):", time_window_minutes)

    components, relationships = detect_account_relationships(
        posts,
        similarity_threshold,
        time_window_minutes
    )

    report = build_coordination_report(
        posts,
        components,
        relationships
    )

    json_path, csv_path = export_results(
        investigation_id,
        report,
        relationships,
        total_accounts
    )

    print("\nDETECTION RESULTS")
    print("-----------------")
    print("Accounts analysed:", total_accounts)
    print("Account relationships found:", len(relationships))
    print("Coordination groups found:", len(report))

    for group in report:

        print("\n", group["coordination_group_id"])
        print("Accounts:", group["account_count"])
        print("Posts:", group["post_count"])
        print("Platforms:", ", ".join(group["platforms"]))
        print(
            "Average coordination score:",
            group["average_coordination_score"]
        )
        print("Evidence:")

        for reason in group["evidence_reasons"]:
            print(" -", reason)

        print("Members:", ", ".join(group["usernames"]))

    print("\nEXPORTS")
    print("-------")
    print("JSON:", json_path)
    print("CSV:", csv_path)

    print("\nCoordination detection completed!")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch Coordinated Activity Detection"
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        default=1
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.30
    )

    parser.add_argument(
        "--window",
        type=int,
        default=15
    )

    args = parser.parse_args()

    if not 0 < args.threshold <= 1:
        parser.error("Threshold must be greater than 0 and at most 1.")

    if args.window <= 0:
        parser.error("Time window must be greater than zero.")

    run_coordination_detection(
        args.investigation_id,
        args.threshold,
        args.window
    )
