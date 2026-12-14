"""
SocialWatch - Multilingual Hybrid Search Engine

Search methods:
1. Keyword matching
2. Regular-expression matching
3. Fuzzy matching using RapidFuzz
4. Multilingual semantic matching using Sentence Transformers

The hybrid score is a weighted average of methods that actually
matched. It is a ranking score, not a probability.

Supported semantic model languages include English, Russian,
Chinese, Korean and Arabic. Model quality varies by language and
must be validated with representative data.
"""

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure the project root is on sys.path when this file is run directly
# as: python processing\\hybrid_search.py
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import numpy as np
from rapidfuzz import fuzz
from sentence_transformers import SentenceTransformer

from database.db import get_connection


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

EXPORT_DIR = BASE_DIR / "exports"

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

FUZZY_THRESHOLD = 80
SEMANTIC_THRESHOLD = 0.45
FINAL_SCORE_THRESHOLD = 0.30

# These weights are relative ranking weights. They are
# re-normalized over the methods that matched each post.
METHOD_WEIGHTS = {
    "keyword": 0.20,
    "regex": 0.15,
    "fuzzy": 0.15,
    "semantic": 0.50,
}

MODEL = None


# --------------------------------------------------
# INPUT UTILITIES
# --------------------------------------------------

def parse_list(value):
    """Parse comma-separated values and remove duplicates."""
    if not value:
        return []

    return list(dict.fromkeys(
        item.strip()
        for item in value.split(",")
        if item.strip()
    ))


def parse_regex_list(value):
    """Parse semicolon-separated regular expressions."""
    if not value:
        return []

    return [
        item.strip()
        for item in value.split(";")
        if item.strip()
    ]


# --------------------------------------------------
# MODEL LOADING
# --------------------------------------------------

def load_semantic_model():
    """Load and cache the multilingual Sentence Transformer."""
    global MODEL

    if MODEL is None:
        print("\nLoading multilingual semantic model...")
        print("Model:", MODEL_NAME)
        print("Device: CPU")

        MODEL = SentenceTransformer(
            MODEL_NAME,
            device="cpu"
        )

        print("Multilingual model loaded successfully!")

    return MODEL


# --------------------------------------------------
# DATABASE RETRIEVAL
# --------------------------------------------------

def fetch_investigation_posts(investigation_id):
    """Retrieve all posts linked to one investigation."""
    query = """
        SELECT
            p.post_id,
            p.external_post_id,
            ip.investigation_id,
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
        FROM investigation_posts ip
        INNER JOIN posts p
            ON p.post_id = ip.post_id
        WHERE ip.investigation_id = ?
        ORDER BY p.published_at ASC
    """

    with get_connection() as connection:
        rows = connection.execute(
            query,
            (investigation_id,)
        ).fetchall()

    return [dict(row) for row in rows]

# --------------------------------------------------
# SEARCH METHOD 1: KEYWORD MATCHING
# --------------------------------------------------

def keyword_search(text, search_terms):
    """Identify exact keyword and phrase matches."""
    text_normalized = (text or "").casefold()
    matches = []

    for term in search_terms:
        if term.casefold() in text_normalized:
            matches.append(term)

    return {
        "matched": bool(matches),
        "score": 1.0 if matches else 0.0,
        "evidence": matches,
    }


# --------------------------------------------------
# SEARCH METHOD 2: REGEX MATCHING
# --------------------------------------------------

def regex_search(text, regex_patterns):
    """Identify configured regular-expression matches."""
    matches = []
    text = text or ""

    for pattern in regex_patterns:
        # Basic safeguard against excessively long user patterns.
        if len(pattern) > 250:
            continue

        try:
            compiled_pattern = re.compile(
                pattern,
                re.IGNORECASE
            )
            result = compiled_pattern.search(text)

            if result:
                matches.append({
                    "pattern": pattern,
                    "matched_text": result.group(0),
                })

        except re.error as error:
            raise ValueError(
                f"Invalid regex pattern '{pattern}': {error}"
            ) from error

    return {
        "matched": bool(matches),
        "score": 1.0 if matches else 0.0,
        "evidence": matches,
    }


# --------------------------------------------------
# SEARCH METHOD 3: FUZZY MATCHING
# --------------------------------------------------



def fuzzy_search(text, search_terms):
    """
    Identify approximate entity-name matches using
    token-level similarity.

    Every token must meet a minimum similarity threshold.
    This reduces false matches caused by one shared word
    in otherwise unrelated phrases.
    """

    text_normalized = (text or "").casefold()

    tokens = re.findall(
        r"\b[\w]+\b",
        text_normalized,
        flags=re.UNICODE
    )

    matches = []

    MIN_TOKEN_SIMILARITY = 70

    for term in search_terms:

        if not term:
            continue

        term_tokens = re.findall(
            r"\b[\w]+\b",
            term.casefold(),
            flags=re.UNICODE
        )

        if not term_tokens:
            continue

        term_length = len(term_tokens)

        # Compare equal-sized token windows only.
        for start in range(len(tokens) - term_length + 1):

            candidate_tokens = tokens[
                start:start + term_length
            ]

            token_scores = [
                fuzz.ratio(term_token, candidate_token)
                for term_token, candidate_token
                in zip(term_tokens, candidate_tokens)
            ]

            # Every token must meet the minimum similarity.
            if not all(
                score >= MIN_TOKEN_SIMILARITY
                for score in token_scores
            ):
                continue

            average_similarity = (
                sum(token_scores) / len(token_scores)
            )

            if average_similarity >= FUZZY_THRESHOLD:

                candidate = " ".join(candidate_tokens)

                matches.append({
                    "term": term,
                    "candidate": candidate,
                    "token_scores": [
                        round(score / 100, 4)
                        for score in token_scores
                    ],
                    "similarity": round(
                        average_similarity / 100,
                        4
                    )
                })

    best_score = max(
        (
            item["similarity"]
            for item in matches
        ),
        default=0.0
    )

    return {
        "matched": bool(matches),
        "score": best_score,
        "evidence": matches
    }


# --------------------------------------------------
# SEARCH METHOD 4: SEMANTIC MATCHING
# --------------------------------------------------

def semantic_search(query, posts):
    """
    Compare query meaning with post meaning.

    The multilingual embedding model supports cross-lingual
    semantic retrieval, but results must be validated per language.
    """
    if not posts:
        return []

    model = load_semantic_model()

    texts = [
        post.get("text") or ""
        for post in posts
    ]

    query_embedding = model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    post_embeddings = model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    similarities = np.dot(
        post_embeddings,
        query_embedding[0]
    )

    # Cosine similarity can be negative. For this ranking pipeline,
    # negative values are represented as zero.
    return [
        max(0.0, float(score))
        for score in similarities
    ]


# --------------------------------------------------
# RESULT FUSION
# --------------------------------------------------

def calculate_hybrid_score(
    keyword_result,
    regex_result,
    fuzzy_result,
    semantic_score,
    semantic_enabled=True
):
    """
    Calculate a weighted average using only matched methods.

    This prevents a method that did not match from reducing
    the score. The resulting value is a ranking score, not
    a calibrated probability or confidence percentage.
    """
    matched_signals = {}

    if keyword_result.get("matched"):
        matched_signals["keyword"] = (
            float(keyword_result.get("score", 0.0)),
            METHOD_WEIGHTS["keyword"]
        )

    if regex_result.get("matched"):
        matched_signals["regex"] = (
            float(regex_result.get("score", 0.0)),
            METHOD_WEIGHTS["regex"]
        )

    if fuzzy_result.get("matched"):
        matched_signals["fuzzy"] = (
            float(fuzzy_result.get("score", 0.0)),
            METHOD_WEIGHTS["fuzzy"]
        )

    if (
        semantic_enabled
        and semantic_score >= SEMANTIC_THRESHOLD
    ):
        matched_signals["semantic"] = (
            float(semantic_score),
            METHOD_WEIGHTS["semantic"]
        )

    if not matched_signals:
        return 0.0

    weighted_total = sum(
        score * weight
        for score, weight in matched_signals.values()
    )

    total_weight = sum(
        weight
        for _, weight in matched_signals.values()
    )

    if total_weight == 0:
        return 0.0

    return round(weighted_total / total_weight, 4)


# --------------------------------------------------
# MAIN HYBRID SEARCH
# --------------------------------------------------


def run_hybrid_search(
    posts,
    query,
    entity=None,
    aliases=None,
    keywords=None,
    regex_patterns=None,
    semantic_enabled=True
):
    """
    Run entity-gated topic search.

    Entity matching establishes whether a post concerns the requested
    organisation/person. Topic matching independently establishes whether
    the post is relevant to the search query. Entity signals are deliberately
    excluded from the topic relevance score.

    Results are classified as:
      ENTITY_AND_TOPIC_MATCH - entity anchor and topic relevance both match
      ENTITY_ONLY            - entity anchor matches, topic relevance does not

    Posts without an entity anchor are excluded.
    """
    aliases = aliases or []
    keywords = keywords or []
    regex_patterns = regex_patterns or []

    entity_terms = list(dict.fromkeys(
        [term.strip() for term in ([entity] if entity else []) + aliases if term and term.strip()]
    ))

    # Backward compatibility with the earlier query-as-entity workflow.
    if not entity_terms:
        entity_terms = [query]

    topic_terms = list(dict.fromkeys(
        [query] + [term for term in keywords if term]
    ))

    print("\nSOCIALWATCH - HYBRID SEARCH")
    print("--------------------------------")
    print("Posts to analyse:", len(posts))
    print("Topic query:", query)
    print("Entity anchor:", entity or (entity_terms[0] if entity_terms else "Not supplied"))
    print("Entity terms:", entity_terms)
    print("Topic keywords:", keywords)
    print("Regex patterns:", len(regex_patterns))

    print("\nEnabled search methods:")
    print("- Entity keyword matching")
    print("- Entity fuzzy matching")
    print("- Topic keyword matching")
    print("- Topic regex matching")
    print("- Topic fuzzy matching")
    if semantic_enabled:
        print("- Multilingual semantic matching")

    # Semantic scores are calculated against the topic query, never the entity.
    semantic_scores = [0.0] * len(posts)
    if semantic_enabled:
        semantic_scores = semantic_search(query, posts)

    results = []
    counts = {
        "ENTITY_AND_TOPIC_MATCH": 0,
        "ENTITY_ONLY": 0,
    }

    for index, post in enumerate(posts):
        text = post.get("text") or ""

        # Entity gate: exact or fuzzy entity evidence is required.
        entity_keyword_result = keyword_search(text, entity_terms)
        entity_fuzzy_result = fuzzy_search(text, entity_terms)
        entity_anchor = (
            entity_keyword_result["matched"]
            or entity_fuzzy_result["matched"]
        )
        if not entity_anchor:
            continue

        # Topic relevance: all scoring signals refer to the topic, not entity.
        topic_keyword_result = keyword_search(text, topic_terms)
        topic_regex_result = regex_search(text, regex_patterns)
        topic_fuzzy_result = fuzzy_search(text, topic_terms)
        context_result = keyword_search(text, keywords)
        semantic_score = semantic_scores[index]
        semantic_matched = (
            semantic_enabled
            and semantic_score >= SEMANTIC_THRESHOLD
        )

        topic_methods = []
        if topic_keyword_result["matched"]:
            topic_methods.append("keyword")
        if topic_regex_result["matched"]:
            topic_methods.append("regex")
        if topic_fuzzy_result["matched"]:
            topic_methods.append("fuzzy")
        if semantic_matched:
            topic_methods.append("semantic")

        topic_score = calculate_hybrid_score(
            topic_keyword_result,
            topic_regex_result,
            topic_fuzzy_result,
            semantic_score,
            semantic_enabled
        )

        topic_relevant = bool(topic_methods) and topic_score >= FINAL_SCORE_THRESHOLD
        relevance_status = (
            "ENTITY_AND_TOPIC_MATCH" if topic_relevant else "ENTITY_ONLY"
        )
        counts[relevance_status] += 1

        result = post.copy()
        result["relevance_status"] = relevance_status
        result["entity_match_methods"] = [
            name for name, matched in (
                ("keyword", entity_keyword_result["matched"]),
                ("fuzzy", entity_fuzzy_result["matched"]),
            ) if matched
        ]
        result["topic_match_methods"] = topic_methods
        # Keep this field for compatibility; it now explicitly means topic methods.
        result["matched_methods"] = topic_methods
        result["match_evidence"] = {
            "entity_keyword": entity_keyword_result["evidence"],
            "entity_fuzzy": entity_fuzzy_result["evidence"],
            "topic_keyword": topic_keyword_result["evidence"],
            "topic_regex": topic_regex_result["evidence"],
            "topic_fuzzy": topic_fuzzy_result["evidence"],
            "context_keywords": context_result["evidence"],
            "semantic_similarity": round(semantic_score, 4),
        }
        result["topic_relevance_score"] = topic_score if topic_relevant else 0.0
        # Retain the legacy key, but it now represents topic relevance only.
        result["hybrid_score"] = result["topic_relevance_score"]
        result["semantic_similarity"] = round(semantic_score, 4)
        results.append(result)

    # Topic-relevant posts first; entity-only matches remain visible but score zero.
    results.sort(
        key=lambda item: (
            item["relevance_status"] == "ENTITY_AND_TOPIC_MATCH",
            item["topic_relevance_score"],
        ),
        reverse=True
    )

    print("\nEntity-first filtering completed.")
    print("Entity-matched posts:", len(results))
    print("Entity + topic matches:", counts["ENTITY_AND_TOPIC_MATCH"])
    print("Entity-only matches:", counts["ENTITY_ONLY"])
    return results

# --------------------------------------------------
# DEDUPLICATION
# --------------------------------------------------

def deduplicate_results(results):
    """Remove duplicate posts while retaining source identity."""
    unique_results = {}

    for result in results:
        external_id = result.get("external_post_id")

        if external_id:
            key = (
                result.get("platform"),
                external_id
            )
        else:
            key = (
                "database",
                result.get("post_id")
            )

        if key not in unique_results:
            unique_results[key] = result

    return list(unique_results.values())


# --------------------------------------------------
# EXPORT
# --------------------------------------------------

def export_results(investigation_id, query, results):
    """Export hybrid search results into JSON and CSV."""
    EXPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    json_path = EXPORT_DIR / (
        f"hybrid_search_{investigation_id}.json"
    )

    csv_path = EXPORT_DIR / (
        f"hybrid_search_{investigation_id}.csv"
    )

    output = {
        "investigation_id": investigation_id,
        "query": query,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "total_results": len(results),
        "platforms": sorted({
            item.get("platform", "")
            for item in results
        }),
        "source_types": sorted({
            item.get("source_type", "")
            for item in results
        }),
        "results": results,
    }

    with open(
        json_path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    fields = [
        "external_post_id",
        "platform",
        "username",
        "text",
        "published_at",
        "url",
        "source_type",
        "language",
        "relevance_status",
        "entity_match_methods",
        "topic_match_methods",
        "matched_methods",
        "topic_relevance_score",
        "hybrid_score",
        "semantic_similarity",
    ]

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fields,
            extrasaction="ignore"
        )

        writer.writeheader()

        for result in results:
            row = result.copy()
            row["entity_match_methods"] = ", ".join(
                result.get("entity_match_methods", [])
            )
            row["topic_match_methods"] = ", ".join(
                result.get("topic_match_methods", [])
            )
            row["matched_methods"] = ", ".join(
                result.get("matched_methods", [])
            )
            writer.writerow(row)

    return json_path, csv_path


# --------------------------------------------------
# COMMAND LINE INTERFACE
# --------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="SocialWatch Multilingual Hybrid Search"
    )

    parser.add_argument(
        "--investigation-id",
        type=int,
        required=True
    )

    parser.add_argument(
        "--query",
        required=True,
        help="Natural-language search query"
    )

    parser.add_argument(
        "--entity",
        default="",
        help="Primary entity anchor, e.g. Acme Bank"
    )

    parser.add_argument(
        "--aliases",
        default="",
        help="Comma-separated additional entity names or aliases"
    )

    parser.add_argument(
        "--keywords",
        default=""
    )

    parser.add_argument(
        "--regex",
        default="",
        help="Semicolon-separated regex patterns"
    )

    parser.add_argument(
        "--disable-semantic",
        action="store_true"
    )

    args = parser.parse_args()

    posts = fetch_investigation_posts(
        args.investigation_id
    )

    if not posts:
        parser.error(
            "No posts found for this investigation ID."
        )

    results = run_hybrid_search(
        posts=posts,
        query=args.query,
        entity=args.entity.strip() or None,
        aliases=parse_list(args.aliases),
        keywords=parse_list(args.keywords),
        regex_patterns=parse_regex_list(args.regex),
        semantic_enabled=not args.disable_semantic
    )

    results = deduplicate_results(results)

    print("\nHYBRID SEARCH RESULTS")
    print("---------------------")
    print("Posts analysed:", len(posts))
    print("Entity-matched posts:", len(results))
    print("Entity + topic matches:", sum(1 for item in results if item.get("relevance_status") == "ENTITY_AND_TOPIC_MATCH"))
    print("Entity-only matches:", sum(1 for item in results if item.get("relevance_status") == "ENTITY_ONLY"))

    print("\nTOP RESULTS")
    print("-----------")

    for result in results[:10]:
        print("\nPlatform:", result.get("platform"))
        print("Username:", result.get("username"))
        print("Text:", result.get("text"))
        print("Relevance status:", result.get("relevance_status"))
        print("Entity methods:", ", ".join(result.get("entity_match_methods", [])))
        print("Topic methods:", ", ".join(result.get("topic_match_methods", [])))
        print("Topic relevance score:", result.get("topic_relevance_score"))
        print(
            "Semantic similarity:",
            result.get("semantic_similarity")
        )
        print("Source:", result.get("source_type"))

    json_path, csv_path = export_results(
        args.investigation_id,
        args.query,
        results
    )

    print("\nEXPORTS")
    print("-------")
    print("JSON:", json_path)
    print("CSV:", csv_path)
    print("\nHybrid search completed!")


if __name__ == "__main__":
    main()
