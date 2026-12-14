
import argparse
import csv
from itertools import combinations
from pathlib import Path

from database.db import get_connection
from processing.simhash_engine import compare_texts
from detection.entity_consistency import check_entity_consistency


BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"


def evaluate_investigation(investigation_id, threshold, entity_terms):

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    # Load investigation posts
    connection = get_connection()

    investigation = connection.execute(
        """
        SELECT investigation_id, topic
        FROM investigations
        WHERE investigation_id = ?
        """,
        (investigation_id,)
    ).fetchone()

    if investigation is None:
        connection.close()
        raise ValueError(
            f"Investigation ID {investigation_id} does not exist."
        )

    posts = connection.execute(
        """
        SELECT
            post_id,
            platform,
            username,
            published_at,
            text,
            source_type
        FROM posts
        WHERE investigation_id = ?
        ORDER BY post_id
        """,
        (investigation_id,)
    ).fetchall()

    connection.close()

    total_posts = len(posts)

    if total_posts < 2:
        print("Not enough posts to compare.")
        return

    # Counters
    total_pairs = 0
    near_duplicate_pairs = 0
    retained_candidates = 0
    analyst_review_pairs = 0
    non_duplicate_pairs = 0

    results = []

    # Compare every unique pair of posts
    for post_a, post_b in combinations(posts, 2):

        total_pairs += 1

        text_a = post_a["text"]
        text_b = post_b["text"]

        # Stage 1: SimHash
        simhash_result = compare_texts(text_a, text_b)

        distance = simhash_result["hamming_distance"]
        similarity = simhash_result["similarity"]

        # Stage 2: Apply entity consistency only to
        # pairs passing the SimHash threshold
        if distance <= threshold:

            near_duplicate_pairs += 1

            entity_result = check_entity_consistency(
                text_a,
                text_b,
                entity_terms
            )

            if entity_result["consistent"]:
                decision = "RETAIN_CANDIDATE"
                retained_candidates += 1
            else:
                decision = "ANALYST_REVIEW"
                analyst_review_pairs += 1

            aliases_a = ", ".join(
                entity_result["entities_in_a"]
            )

            aliases_b = ", ".join(
                entity_result["entities_in_b"]
            )

        else:
            decision = "NOT_NEAR_DUPLICATE"
            non_duplicate_pairs += 1
            aliases_a = ""
            aliases_b = ""

        results.append({
            "post_id_a": post_a["post_id"],
            "post_id_b": post_b["post_id"],
            "username_a": post_a["username"],
            "username_b": post_b["username"],
            "platform_a": post_a["platform"],
            "platform_b": post_b["platform"],
            "published_at_a": post_a["published_at"],
            "published_at_b": post_b["published_at"],
            "source_a": post_a["source_type"],
            "source_b": post_b["source_type"],
            "hamming_distance": distance,
            "similarity": similarity,
            "entity_aliases_a": aliases_a,
            "entity_aliases_b": aliases_b,
            "decision": decision,
            "text_a": text_a,
            "text_b": text_b
        })

    # Export all comparisons for auditability
    output_file = (
        EXPORT_DIR /
        f"simhash_entity_investigation_{investigation_id}.csv"
    )

    fieldnames = list(results[0].keys())

    with output_file.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as csv_file:

        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(results)

    # Print evaluation summary
    print("=" * 75)
    print("SOCIALWATCH - DATABASE SIMHASH + ENTITY EVALUATION")
    print("=" * 75)

    print("Investigation ID:", investigation_id)
    print("Organisation:", investigation["topic"])
    print("Posts analysed:", total_posts)
    print("Configured aliases:", entity_terms)
    print("SimHash threshold:", threshold)

    print("\nPAIR COMPARISON SUMMARY")
    print("-" * 75)

    print("Total possible pairs:", total_pairs)
    print("Pairs passing SimHash:", near_duplicate_pairs)
    print("Retained candidates:", retained_candidates)
    print("Analyst review pairs:", analyst_review_pairs)
    print("Not near-duplicate pairs:", non_duplicate_pairs)

    print("\nVALIDATION CHECK")
    print("-" * 75)

    print(
        "Pair count reconciliation:",
        total_pairs == (
            retained_candidates
            + analyst_review_pairs
            + non_duplicate_pairs
        )
    )

    print(
        "Near-duplicate reconciliation:",
        near_duplicate_pairs == (
            retained_candidates
            + analyst_review_pairs
        )
    )

    print("\nEXPORT")
    print("-" * 75)
    print("CSV file:", output_file)

    print("\nDATABASE EVALUATION COMPLETED")


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate SimHash and entity consistency "
            "against SocialWatch database posts."
        )
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        required=True
    )

    parser.add_argument(
        "--threshold",
        type=int,
        default=16
    )

    parser.add_argument(
        "--aliases",
        default="Acme Bank,Acme,ABK"
    )

    args = parser.parse_args()

    if not 0 <= args.threshold <= 64:
        parser.error("Threshold must be between 0 and 64.")

    entity_terms = [
        term.strip()
        for term in args.aliases.split(",")
        if term.strip()
    ]

    if not entity_terms:
        parser.error("At least one organisation alias is required.")

    evaluate_investigation(
        args.investigation_id,
        args.threshold,
        entity_terms
    )


if __name__ == "__main__":
    main()
