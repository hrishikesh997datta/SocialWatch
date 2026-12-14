
"""
SocialWatch - Narrative Detection Engine

Purpose:
1. Retrieve posts from SQLite.
2. Convert post text into TF-IDF vectors.
3. Calculate cosine similarity.
4. Cluster similar posts using DBSCAN.
5. Export narrative clusters into JSON and CSV.

Important:
These are similarity-based candidate narratives.
They require analyst validation and are not proof of coordinated activity.
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from database.db import get_connection


BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"


def fetch_posts(investigation_id):
    """Retrieve posts for a specific investigation."""

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                post_id,
                external_post_id,
                platform,
                username,
                text,
                published_at,
                url,
                likes,
                shares,
                views,
                comments
            FROM posts
            WHERE investigation_id = ?
            ORDER BY published_at
            """,
            (investigation_id,)
        ).fetchall()

    return [dict(row) for row in rows]


def cluster_narratives(posts, similarity_threshold=0.28):
    """
    Group similar posts using TF-IDF and DBSCAN.

    similarity_threshold:
        Minimum cosine similarity required for two posts
        to be considered neighbours.

    DBSCAN eps is calculated as 1 - similarity threshold.
    """

    if not posts:
        return [], []

    texts = [post["text"] for post in posts]

    # Convert text into numerical TF-IDF vectors.
    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True
    )

    tfidf_matrix = vectorizer.fit_transform(texts)

    # Calculate pairwise cosine similarity.
    similarity_matrix = cosine_similarity(tfidf_matrix)

    # Convert similarity into cosine distance.
    distance_matrix = 1 - similarity_matrix

    # Handle floating-point precision errors
    import numpy as np

    distance_matrix = np.clip(distance_matrix, 0.0, 2.0)

    # Ensure every post has zero distance from itself.
    np.fill_diagonal(distance_matrix, 0.0)

    # DBSCAN groups posts based on the distance threshold.
    model = DBSCAN(
        eps=1 - similarity_threshold,
        min_samples=2,
        metric="precomputed"
    )

    labels = model.fit_predict(distance_matrix)

    return labels, similarity_matrix


def build_narrative_report(posts, labels, similarity_matrix):
    """Create explainable narrative cluster summaries."""

    clusters = {}

    for index, label in enumerate(labels):

        # -1 represents posts that did not join a cluster.
        if label == -1:
            continue

        cluster_id = f"NAR-{label + 1:03d}"

        if cluster_id not in clusters:
            clusters[cluster_id] = []

        clusters[cluster_id].append(index)

    report = []
    post_results = []

    for cluster_id, indices in clusters.items():

        cluster_posts = [posts[index] for index in indices]

        platforms = sorted({
            post["platform"] for post in cluster_posts
        })

        dates = [
            post["published_at"] for post in cluster_posts
        ]

        # Find the post with the highest average similarity
        # to other posts in the same cluster.
        if len(indices) > 1:
            average_similarities = []

            for index in indices:
                other_indices = [
                    other for other in indices if other != index
                ]

                average_score = sum(
                    similarity_matrix[index][other]
                    for other in other_indices
                ) / len(other_indices)

                average_similarities.append(average_score)

            representative_index = indices[
                average_similarities.index(max(average_similarities))
            ]
        else:
            representative_index = indices[0]

        representative_post = posts[representative_index]

        cluster_summary = {
            "narrative_id": cluster_id,
            "post_count": len(cluster_posts),
            "platforms": platforms,
            "first_observed": min(dates),
            "last_observed": max(dates),
            "representative_post": representative_post["text"],
            "post_ids": [
                post["external_post_id"] for post in cluster_posts
            ]
        }

        report.append(cluster_summary)

        for index in indices:
            post_results.append({
                "narrative_id": cluster_id,
                "post_id": posts[index]["external_post_id"],
                "platform": posts[index]["platform"],
                "username": posts[index]["username"],
                "published_at": posts[index]["published_at"],
                "text": posts[index]["text"],
                "url": posts[index]["url"]
            })

    return report, post_results


def export_results(investigation_id, report, post_results, total_posts):
    """Export narrative results into JSON and CSV."""

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = EXPORT_DIR / (
        f"narratives_investigation_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"narrative_posts_investigation_{investigation_id}.csv"
    )

    output = {
        "investigation_id": investigation_id,
        "total_posts_analysed": total_posts,
        "narrative_clusters_found": len(report),
        "unclustered_posts": total_posts - len(post_results),
        "method": "TF-IDF + cosine similarity + DBSCAN",
        "narratives": report
    }

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(output, file, indent=4, ensure_ascii=False)

    fieldnames = [
        "narrative_id",
        "post_id",
        "platform",
        "username",
        "published_at",
        "text",
        "url"
    ]

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(post_results)

    return json_path, csv_path


def run_narrative_detection(investigation_id, similarity_threshold=0.28):

    print("\nSOCIALWATCH - NARRATIVE DETECTION")
    print("--------------------------------")

    posts = fetch_posts(investigation_id)

    if not posts:
        print("No posts found for this investigation.")
        return

    print("Posts retrieved:", len(posts))
    print("Similarity threshold:", similarity_threshold)

    labels, similarity_matrix = cluster_narratives(
        posts,
        similarity_threshold
    )

    report, post_results = build_narrative_report(
        posts,
        labels,
        similarity_matrix
    )

    json_path, csv_path = export_results(
        investigation_id,
        report,
        post_results,
        len(posts)
    )

    clustered_posts = len(post_results)
    unclustered_posts = len(posts) - clustered_posts

    print("\nDETECTION RESULTS")
    print("-----------------")
    print("Total posts analysed:", len(posts))
    print("Narrative clusters found:", len(report))
    print("Posts assigned to clusters:", clustered_posts)
    print("Unclustered posts:", unclustered_posts)

    for narrative in report:
        print("\n", narrative["narrative_id"])
        print("Posts:", narrative["post_count"])
        print("Platforms:", ", ".join(narrative["platforms"]))
        print("Representative post:", narrative["representative_post"])

    print("\nEXPORTS")
    print("-------")
    print("JSON:", json_path)
    print("CSV:", csv_path)
    print("\nNarrative detection completed!")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch Narrative Detection"
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        default=1
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.28
    )

    args = parser.parse_args()

    if not 0 < args.threshold <= 1:
        parser.error("Threshold must be greater than 0 and at most 1.")

    run_narrative_detection(
        args.investigation_id,
        args.threshold
    )
