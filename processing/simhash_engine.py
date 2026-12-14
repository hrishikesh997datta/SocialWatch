
"""
SocialWatch - SimHash Engine v3

Purpose:
Detect lexical near-duplicate social media posts.

Feature configuration:
1. Unicode NFC normalisation.
2. Unicode-aware token extraction.
3. Word unigrams.
4. Word bigrams.
5. Word trigrams.
6. Character bigrams and trigrams.
7. Unweighted feature representation.
8. 64-bit SimHash fingerprints.
9. Hamming distance comparison.
10. JSON and CSV exports.

Important:
SimHash measures lexical fingerprint similarity.
It does not establish semantic equivalence,
coordination, maliciousness, or intent.

The feature extraction mirrors the experimental
Configuration C in detection/compare_simhash_features.py.

The default production threshold remains 6 until
the production implementation is independently validated.
"""

import re
import json
import csv
import argparse
import unicodedata
import sys

from pathlib import Path
from itertools import combinations

# Ensure the SocialWatch project root is importable when this file
# is executed directly from the project root.
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from simhash import Simhash


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

EXPORT_DIR = BASE_DIR / "exports"

HASH_BITS = 64

# Retained until production validation is completed.
DEFAULT_MAX_DISTANCE = 6

CHAR_NGRAM_SIZES = (2, 3)


# --------------------------------------------------
# TEXT NORMALISATION
# --------------------------------------------------

def normalize_text(text):
    """
    Normalize text while preserving Unicode scripts.
    """

    if not isinstance(text, str):
        return ""

    text = unicodedata.normalize("NFC", text)
    text = text.casefold()

    # Remove URLs.
    text = re.sub(
        r"https?://\S+|www\.\S+",
        " ",
        text
    )

    # Remove invisible formatting characters.
    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Cf"
    )

    # Preserve Unicode letters, marks, numbers and spaces.
    text = "".join(
        char if (
            unicodedata.category(char)[0] in ("L", "M", "N")
            or char.isspace()
        ) else " "
        for char in text
    )

    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------
# TOKEN EXTRACTION
# --------------------------------------------------

def get_tokens(text):
    """
    Extract Unicode-aware tokens.

    For scripts without whitespace-separated words,
    such as Chinese, the complete sequence may be
    returned as one token. Character n-grams provide
    additional matching features for these scripts.
    """

    normalized = normalize_text(text)

    return re.findall(
        r"\w+",
        normalized,
        flags=re.UNICODE
    )


# --------------------------------------------------
# WORD N-GRAM FEATURES
# --------------------------------------------------

def get_word_ngrams(text):
    """
    Generate word unigrams, bigrams and trigrams.
    """

    tokens = get_tokens(text)

    features = []

    # Unigrams.
    features.extend(
        "UNI:" + token
        for token in tokens
    )

    # Bigrams.
    for index in range(len(tokens) - 1):

        features.append(
            "BI:" + " ".join(tokens[index:index + 2])
        )

    # Trigrams.
    for index in range(len(tokens) - 2):

        features.append(
            "TRI:" + " ".join(tokens[index:index + 3])
        )

    return features


# --------------------------------------------------
# CHARACTER N-GRAM FEATURES
# --------------------------------------------------

def get_character_ngrams(text):
    """
    Generate character bigrams and trigrams.

    Whitespace is removed before generating character
    n-grams. This also supports scripts where word
    boundaries are not represented by spaces.
    """

    normalized = normalize_text(text)
    compact = normalized.replace(" ", "")

    features = []

    for size in CHAR_NGRAM_SIZES:

        for index in range(len(compact) - size + 1):

            features.append(
                "CHAR:" + compact[index:index + size]
            )

    return features


# --------------------------------------------------
# COMPLETE FEATURE EXTRACTION
# --------------------------------------------------

def extract_features(text):
    """
    Configuration C:
    Word unigrams + bigrams + trigrams
    + character bigrams and trigrams.

    Features are unweighted to match the
    controlled experiment.
    """

    normalized = normalize_text(text)

    if not normalized:
        return []

    features = get_word_ngrams(normalized)

    features.extend(
        get_character_ngrams(normalized)
    )

    return features


# --------------------------------------------------
# SIMHASH FINGERPRINT GENERATION
# --------------------------------------------------

def generate_fingerprint(text):
    """
    Generate an unweighted 64-bit SimHash fingerprint.
    """

    features = extract_features(text)

    if not features:
        return None

    return Simhash(
        features,
        f=HASH_BITS
    )


# --------------------------------------------------
# TEXT COMPARISON
# --------------------------------------------------

def compare_texts(text_a, text_b):
    """
    Compare two messages using Hamming distance.

    Similarity is calculated as:
    1 - (Hamming distance / hash bits)

    This is a bit-agreement measure, not a
    calibrated probability or semantic score.
    """

    hash_a = generate_fingerprint(text_a)
    hash_b = generate_fingerprint(text_b)

    if hash_a is None or hash_b is None:

        return {
            "hamming_distance": None,
            "similarity": None
        }

    distance = hash_a.distance(hash_b)

    similarity = 1 - (distance / HASH_BITS)

    return {
        "hamming_distance": distance,
        "similarity": round(similarity, 4)
    }


# --------------------------------------------------
# DATABASE LOADING
# --------------------------------------------------

def load_posts(investigation_id):
    """
    Retrieve posts from the SocialWatch SQLite database.
    """

    from database.db import get_connection

    connection = get_connection()

    try:

        rows = connection.execute(
            """
            SELECT
                p.post_id,
                p.external_post_id,
                p.platform,
                p.username,
                p.text,
                p.published_at,
                p.url,
                p.source_type
            FROM investigation_posts ip
            INNER JOIN posts p
                ON p.post_id = ip.post_id
            WHERE ip.investigation_id = ?
            ORDER BY p.published_at
            """,
            (investigation_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


# --------------------------------------------------
# NEAR-DUPLICATE DETECTION
# --------------------------------------------------

def find_near_duplicates(
    posts,
    max_distance=DEFAULT_MAX_DISTANCE
):
    """
    Find pairs of posts within the specified
    Hamming distance.

    Current implementation uses pairwise comparison:
    O(n^2) comparisons.
    """

    if not 0 <= max_distance <= HASH_BITS:
        raise ValueError(
            "Maximum Hamming distance must be between 0 and 64."
        )

    fingerprints = []

    for post in posts:

        fingerprint = generate_fingerprint(
            post.get("text", "")
        )

        if fingerprint is not None:

            fingerprints.append(
                (post, fingerprint)
            )

    results = []

    for (post_a, hash_a), (post_b, hash_b) in combinations(
        fingerprints, 2
    ):

        distance = hash_a.distance(hash_b)

        if distance <= max_distance:

            similarity = 1 - (distance / HASH_BITS)

            results.append({
                "post_a": post_a.get("external_post_id"),
                "post_b": post_b.get("external_post_id"),
                "username_a": post_a.get("username"),
                "username_b": post_b.get("username"),
                "platform_a": post_a.get("platform"),
                "platform_b": post_b.get("platform"),
                "published_at_a": post_a.get("published_at"),
                "published_at_b": post_b.get("published_at"),
                "hamming_distance": distance,
                "similarity": round(similarity, 4),
                "text_a": post_a.get("text"),
                "text_b": post_b.get("text"),
                "source_a": post_a.get("source_type"),
                "source_b": post_b.get("source_type")
            })

    results.sort(
        key=lambda item: (
            item["hamming_distance"],
            -item["similarity"]
        )
    )

    return results


# --------------------------------------------------
# JSON AND CSV EXPORTS
# --------------------------------------------------

def export_results(
    results,
    investigation_id,
    max_distance
):
    """
    Export detection results to JSON and CSV.
    """

    EXPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    json_path = EXPORT_DIR / (
        f"simhash_investigation_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"simhash_investigation_{investigation_id}.csv"
    )

    with open(
        json_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            {
                "investigation_id": investigation_id,
                "algorithm": "SimHash",
                "algorithm_version": 3,
                "hash_bits": HASH_BITS,
                "feature_configuration": (
                    "word_unigrams_bigrams_trigrams_"
                    "character_bigrams_trigrams"
                ),
                "feature_weighting": "unweighted",
                "max_hamming_distance": max_distance,
                "similarity_definition": (
                    "1 - Hamming distance / hash bits"
                ),
                "results_count": len(results),
                "results": results
            },
            file,
            indent=4,
            ensure_ascii=False
        )

    fields = [
        "post_a",
        "post_b",
        "username_a",
        "username_b",
        "platform_a",
        "platform_b",
        "published_at_a",
        "published_at_b",
        "hamming_distance",
        "similarity",
        "text_a",
        "text_b",
        "source_a",
        "source_b"
    ]

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(results)

    return json_path, csv_path


# --------------------------------------------------
# MAIN SIMHASH WORKFLOW
# --------------------------------------------------

def run_simhash(
    investigation_id,
    max_distance=DEFAULT_MAX_DISTANCE
):

    if not 0 <= max_distance <= HASH_BITS:
        raise ValueError(
            "Maximum Hamming distance must be between 0 and 64."
        )

    print("\nSOCIALWATCH - SIMHASH DETECTION")
    print("=" * 50)

    posts = load_posts(investigation_id)

    print(f"Investigation ID: {investigation_id}")
    print(f"Posts analysed: {len(posts)}")
    print(f"Hash size: {HASH_BITS} bits")
    print("Feature configuration: C")
    print("Feature weighting: Unweighted")
    print(f"Maximum Hamming distance: {max_distance}")

    results = find_near_duplicates(
        posts,
        max_distance
    )

    print(
        f"\nNear-duplicate pairs found: {len(results)}"
    )

    for result in results[:15]:

        print("\n--------------------------------")

        print(
            f"Similarity: {result['similarity']}"
        )

        print(
            f"Hamming distance: "
            f"{result['hamming_distance']}"
        )

        print(
            f"Post A: {result['post_a']} "
            f"({result['platform_a']})"
        )

        print(
            f"Post B: {result['post_b']} "
            f"({result['platform_b']})"
        )

        print(f"Account A: {result['username_a']}")
        print(f"Account B: {result['username_b']}")

        print(f"Text A: {result['text_a']}")
        print(f"Text B: {result['text_b']}")

    json_path, csv_path = export_results(
        results,
        investigation_id,
        max_distance
    )

    print("\nEXPORTS")
    print("-------")
    print(f"JSON: {json_path}")
    print(f"CSV: {csv_path}")

    print("\nSimHash detection completed!")


# --------------------------------------------------
# COMMAND-LINE INTERFACE
# --------------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SocialWatch SimHash Engine v3"
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        required=True
    )

    parser.add_argument(
        "--max-distance",
        type=int,
        default=DEFAULT_MAX_DISTANCE
    )

    args = parser.parse_args()

    if not 0 <= args.max_distance <= HASH_BITS:

        parser.error(
            "Maximum distance must be between 0 and 64."
        )

    run_simhash(
        args.investigation_id,
        args.max_distance
    )
