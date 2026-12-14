"""
SocialWatch - Coordination Detection (MVP)

Detects cross-account behavioural signals within one investigation.

Detection inputs:
- SimHash lexical similarity between posts from different accounts.
- Temporal proximity between similar posts.
- Shared hashtags and outbound URLs (post permalinks are excluded).
- Shared distinctive keywords as a separate lightweight evidence signal.

Synthetic ground-truth metadata such as coordination_group is used ONLY
for optional evaluation. It is never used to calculate detection scores.

Run from the SocialWatch project root:
    python -m processing.coordination_detection --investigation-id 28

Optional:
    python -m processing.coordination_detection --investigation-id 28 \
        --max-distance 6 --time-window-minutes 30
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from xml.etree.ElementTree import Element, SubElement, ElementTree

BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection
from processing.simhash_engine import generate_fingerprint, HASH_BITS, DEFAULT_MAX_DISTANCE


HASHTAG_RE = re.compile(r"(?<!\w)#([\w]+)", flags=re.UNICODE)
WORD_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
# Generic terms in the synthetic boilerplate/topic are excluded so that
# keyword overlap is more discriminating than simply sharing the tracked entity.
KEYWORD_STOP_WORDS = {
    "about", "acme", "bank", "content", "discussion", "generated",
    "independently", "online", "reference", "socialwatch", "synthetic",
    "testing", "this", "video", "part", "fictional", "campaign",
    "the", "and", "for", "with", "from", "that", "are", "was",
    "were", "has", "have", "into", "their", "they", "people",
    "users", "reportedly", "sharing", "experiences",
}
URL_RE = re.compile(r"https?://[^\s<>\"]+|www\.[^\s<>\"]+", flags=re.IGNORECASE)


def parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc)
        else:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def parse_metadata(value: Any) -> dict:
    if not value:
        return {}
    try:
        result = json.loads(value) if isinstance(value, str) else value
        return result if isinstance(result, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def extract_hashtags(text: str) -> set[str]:
    return {tag.casefold() for tag in HASHTAG_RE.findall(text or "")}


def extract_keywords(text: str) -> set[str]:
    """Extract simple distinctive terms; this is not semantic NLP."""
    terms = {
        token.casefold()
        for token in WORD_RE.findall(text or "")
        if len(token) >= 4
        and not token.isdigit()
        and token.casefold() not in KEYWORD_STOP_WORDS
    }
    return terms


def extract_outbound_urls(text: str) -> set[str]:
    """Extract URLs while excluding platform post permalinks."""
    found = set()
    for raw_url in URL_RE.findall(text or ""):
        candidate = raw_url.rstrip(".,);]}")
        if candidate.lower().startswith("www."):
            candidate = "https://" + candidate
        try:
            parsed = urlparse(candidate)
            host = (parsed.hostname or "").casefold()
            path = (parsed.path or "").casefold()

            # Exclude YouTube video/channel URLs and common post permalinks.
            if host.endswith("youtube.com") and (
                path == "/watch" or path.startswith(("/@", "/channel/", "/c/", "/user/"))
            ):
                continue
            if host in {"youtu.be", "x.com", "twitter.com", "t.me"}:
                continue

            if host:
                found.add(f"{host}{path}".rstrip("/"))
        except ValueError:
            continue
    return found


def load_investigation_posts(investigation_id: int) -> tuple[dict, list[dict]]:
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
                p.external_post_id,
                p.platform,
                p.account_id,
                p.username,
                p.text,
                p.published_at,
                p.url,
                p.raw_metadata_json
            FROM investigation_posts ip
            JOIN posts p ON p.post_id = ip.post_id
            WHERE ip.investigation_id = ?
            ORDER BY p.published_at, p.post_id
            """,
            (investigation_id,),
        ).fetchall()

        posts = []
        for row in rows:
            item = dict(row)
            item["metadata"] = parse_metadata(item.pop("raw_metadata_json", None))
            posts.append(item)

        return dict(investigation), posts
    finally:
        connection.close()


def account_identity(post: dict) -> tuple | None:
    account_id = post.get("account_id")
    if account_id is None:
        return None
    return (post.get("platform"), account_id)


def prepare_posts(posts: list[dict]) -> list[dict]:
    prepared = []
    for post in posts:
        identity = account_identity(post)
        text = post.get("text") or ""
        fingerprint = generate_fingerprint(text)
        if identity is None or fingerprint is None:
            continue

        item = dict(post)
        item["_account_key"] = identity
        item["_fingerprint"] = fingerprint
        item["_timestamp"] = parse_datetime(post.get("published_at"))
        item["_hashtags"] = extract_hashtags(text)
        item["_urls"] = extract_outbound_urls(text)
        item["_keywords"] = extract_keywords(text)
        prepared.append(item)
    return prepared


def compare_cross_account_posts(
    posts: list[dict],
    max_distance: int,
    time_window_minutes: int,
) -> list[dict]:
    """Collect cross-account post-pair evidence from independent signals."""
    prepared = prepare_posts(posts)
    evidence = []

    for post_a, post_b in combinations(prepared, 2):
        if post_a["_account_key"] == post_b["_account_key"]:
            continue

        distance = post_a["_fingerprint"].distance(post_b["_fingerprint"])
        content_similar = distance <= max_distance
        shared_hashtags = sorted(post_a["_hashtags"] & post_b["_hashtags"])
        shared_urls = sorted(post_a["_urls"] & post_b["_urls"])
        shared_keywords = sorted(post_a["_keywords"] & post_b["_keywords"])

        # Require at least two shared distinctive keywords to avoid creating
        # relationships from a single generic/common term.
        keyword_overlap = len(shared_keywords) >= 2
        if not (content_similar or shared_hashtags or shared_urls or keyword_overlap):
            continue

        timestamp_a = post_a["_timestamp"]
        timestamp_b = post_b["_timestamp"]
        time_delta_minutes = None
        temporally_close = False
        if timestamp_a and timestamp_b:
            time_delta_minutes = round(
                abs((timestamp_a - timestamp_b).total_seconds()) / 60, 2
            )
            temporally_close = time_delta_minutes <= time_window_minutes

        signals = []
        if content_similar:
            signals.append("content_similarity")
        if temporally_close:
            signals.append("temporal_proximity")
        if shared_hashtags:
            signals.append("shared_hashtag")
        if shared_urls:
            signals.append("shared_outbound_url")
        if keyword_overlap:
            signals.append("shared_keywords")

        evidence.append({
            "account_a_id": post_a.get("account_id"),
            "account_a": post_a.get("username"),
            "platform_a": post_a.get("platform"),
            "post_a_id": post_a.get("post_id"),
            "external_post_a": post_a.get("external_post_id"),
            "published_at_a": post_a.get("published_at"),
            "account_b_id": post_b.get("account_id"),
            "account_b": post_b.get("username"),
            "platform_b": post_b.get("platform"),
            "post_b_id": post_b.get("post_id"),
            "external_post_b": post_b.get("external_post_id"),
            "published_at_b": post_b.get("published_at"),
            "hamming_distance": distance,
            "simhash_similarity": round(1 - distance / HASH_BITS, 4),
            "content_similar": content_similar,
            "time_delta_minutes": time_delta_minutes,
            "temporally_close": temporally_close,
            "shared_hashtags": shared_hashtags,
            "shared_outbound_urls": shared_urls,
            "shared_keywords": shared_keywords,
            "signals": signals,
            "text_a": post_a.get("text"),
            "text_b": post_b.get("text"),
        })

    evidence.sort(
        key=lambda item: (
            not item["content_similar"],
            item["hamming_distance"],
            item["time_delta_minutes"]
            if item["time_delta_minutes"] is not None else float("inf"),
        )
    )
    return evidence


def aggregate_account_pairs(evidence: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for item in evidence:
        left = (item["platform_a"], item["account_a_id"])
        right = (item["platform_b"], item["account_b_id"])
        pair_key = tuple(sorted((left, right), key=lambda value: (value[0], value[1])))
        grouped[pair_key].append(item)

    results = []
    for pair_key, items in grouped.items():
        left, right = pair_key
        content_count = sum(1 for item in items if item["content_similar"])
        temporal_count = sum(
            1 for item in items if item["content_similar"] and item["temporally_close"]
        )
        shared_hashtags = sorted({
            tag for item in items for tag in item["shared_hashtags"]
        })
        shared_urls = sorted({
            url for item in items for url in item["shared_outbound_urls"]
        })
        shared_keywords = sorted({
            word for item in items for word in item["shared_keywords"]
        })

        # Transparent 100-point MVP score. Each signal family has a fixed cap.
        content_component = min(1.0, content_count / 3) * 35
        temporal_component = min(1.0, temporal_count / 3) * 25
        hashtag_component = min(1.0, len(shared_hashtags) / 3) * 10
        url_component = min(1.0, len(shared_urls) / 2) * 15
        keyword_component = min(1.0, len(shared_keywords) / 5) * 15
        score = round(
            content_component + temporal_component + hashtag_component
            + url_component + keyword_component, 1
        )

        if score >= 60:
            level = "high"
        elif score >= 30:
            level = "moderate"
        else:
            level = "low"

        first_item = items[0]
        results.append({
            "platform_a": left[0],
            "account_a_id": left[1],
            "account_a": first_item["account_a"]
                if first_item["account_a_id"] == left[1]
                else first_item["account_b"],
            "platform_b": right[0],
            "account_b_id": right[1],
            "account_b": first_item["account_b"]
                if first_item["account_b_id"] == right[1]
                else first_item["account_a"],
            "similar_post_pair_count": content_count,
            "evidence_post_pair_count": len(items),
            "temporally_correlated_pair_count": temporal_count,
            "shared_hashtags": shared_hashtags,
            "shared_outbound_urls": shared_urls,
            "shared_keywords": shared_keywords,
            "score_components": {
                "content_similarity": round(content_component, 1),
                "temporal_proximity": round(temporal_component, 1),
                "shared_hashtags": round(hashtag_component, 1),
                "shared_outbound_urls": round(url_component, 1),
                "shared_keywords": round(keyword_component, 1),
            },
            "coordination_indicator_score": score,
            "indicator_level": level,
            "evidence_post_pairs": items,
            "interpretation": (
                "Observed cross-account behavioural similarities warrant review; "
                "this score is a prioritisation indicator, not proof of common control."
            ),
        })

    results.sort(
        key=lambda item: (
            -item["coordination_indicator_score"],
            -item["similar_post_pair_count"],
        )
    )
    return results


def evaluate_synthetic_ground_truth(
    posts: list[dict],
    account_pairs: list[dict],
) -> dict:
    """Evaluate synthetic labels separately; never feeds detection or scoring.

    All synthetic account pairs are evaluable:
    - Shared non-empty coordination_group => positive pair.
    - Different groups, or one/both accounts without a group => negative pair.

    Accounts without synthetic metadata are excluded from this evaluation.
    """
    labels_by_account = defaultdict(set)
    synthetic_by_account = defaultdict(bool)

    for post in posts:
        if post.get("account_id") is None:
            continue
        metadata = post.get("metadata") or {}
        key = (post.get("platform"), post.get("account_id"))
        if metadata.get("synthetic") is True:
            synthetic_by_account[key] = True
        group = metadata.get("coordination_group")
        if group:
            labels_by_account[key].add(str(group))

    known_accounts = sorted(
        [key for key, is_synthetic in synthetic_by_account.items() if is_synthetic],
        key=lambda value: (value[0], value[1]),
    )

    if len(known_accounts) < 2:
        return {
            "available": False,
            "reason": "Fewer than two synthetic accounts with metadata were available.",
        }

    predicted = {
        tuple(sorted(
            ((item["platform_a"], item["account_a_id"]),
             (item["platform_b"], item["account_b_id"])),
            key=lambda value: (value[0], value[1]),
        ))
        for item in account_pairs
        if item["coordination_indicator_score"] >= 30
    }

    actual_positive = set()
    actual_negative = set()
    for account_a, account_b in combinations(known_accounts, 2):
        groups_a = labels_by_account.get(account_a, set())
        groups_b = labels_by_account.get(account_b, set())
        pair = (account_a, account_b)
        if groups_a & groups_b:
            actual_positive.add(pair)
        else:
            # Includes synthetic organic accounts with no campaign group.
            actual_negative.add(pair)

    evaluated = actual_positive | actual_negative
    if not evaluated:
        return {
            "available": False,
            "reason": "No evaluable synthetic account pairs were available.",
        }

    tp = len(predicted & actual_positive)
    fp = len(predicted & actual_negative)
    fn = len(actual_positive - predicted)
    tn = len(actual_negative - predicted)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    accuracy = (tp + tn) / len(evaluated)

    return {
        "available": True,
        "note": (
            "Synthetic ground-truth labels are used only for evaluation, "
            "not detection or scoring. Synthetic accounts without a campaign "
            "group are treated as ungrouped negatives."
        ),
        "evaluated_account_pairs": len(evaluated),
        "positive_account_pairs": len(actual_positive),
        "negative_account_pairs": len(actual_negative),
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4) if recall is not None else None,
        "accuracy": round(accuracy, 4),
    }


def analyse_semantic_similarity(posts: list[dict], top_n: int = 5) -> dict:
    """Explore semantic similarity and provide pair-wise calibration evidence.

    Semantic scores remain diagnostic only: no threshold, labels, or detection
    score changes are applied here.
    """
    usable_posts = [
        post for post in posts
        if account_identity(post) is not None and (post.get("text") or "").strip()
    ]
    if len(usable_posts) < 2:
        return {
            "available": False,
            "reason": "Fewer than two non-empty posts with account IDs were available.",
            "method": "multilingual Sentence Transformers cosine similarity",
            "used_for_detection_score": False,
        }

    import numpy as np
    from statistics import median
    from processing.hybrid_search import load_semantic_model, MODEL_NAME

    model = load_semantic_model()
    texts = [post.get("text") or "" for post in usable_posts]
    embeddings = model.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    account_pair_scores = defaultdict(list)
    account_pair_posts = defaultdict(list)
    all_post_pair_scores = []
    account_names = {}

    for index_a, index_b in combinations(range(len(usable_posts)), 2):
        post_a = usable_posts[index_a]
        post_b = usable_posts[index_b]
        key_a = account_identity(post_a)
        key_b = account_identity(post_b)
        if key_a == key_b:
            continue

        similarity = float(np.dot(embeddings[index_a], embeddings[index_b]))
        similarity = max(-1.0, min(1.0, similarity))
        pair_key = tuple(sorted((key_a, key_b), key=lambda value: (value[0], value[1])))
        account_pair_scores[pair_key].append(similarity)
        account_names[key_a] = post_a.get("username") or str(key_a[1])
        account_names[key_b] = post_b.get("username") or str(key_b[1])

        row = {
            "account_a": post_a.get("username"),
            "platform_a": post_a.get("platform"),
            "account_a_id": post_a.get("account_id"),
            "post_a_id": post_a.get("post_id"),
            "published_at_a": post_a.get("published_at"),
            "account_b": post_b.get("username"),
            "platform_b": post_b.get("platform"),
            "account_b_id": post_b.get("account_id"),
            "post_b_id": post_b.get("post_id"),
            "published_at_b": post_b.get("published_at"),
            "cosine_similarity": round(similarity, 4),
            "text_a": post_a.get("text"),
            "text_b": post_b.get("text"),
        }
        account_pair_posts[pair_key].append(row)
        all_post_pair_scores.append(row)

    all_post_pair_scores.sort(key=lambda item: item["cosine_similarity"], reverse=True)
    account_summaries = []
    top_pairs = []
    for (key_a, key_b), scores in account_pair_scores.items():
        ordered = sorted(scores)
        count = len(ordered)
        summary = {
            "platform_a": key_a[0],
            "account_a_id": key_a[1],
            "account_a": account_names.get(key_a, str(key_a[1])),
            "platform_b": key_b[0],
            "account_b_id": key_b[1],
            "account_b": account_names.get(key_b, str(key_b[1])),
            "cross_account_post_pairs_compared": count,
            "maximum_cosine_similarity": round(max(ordered), 4),
            "mean_cosine_similarity": round(sum(ordered) / count, 4),
            "median_cosine_similarity": round(median(ordered), 4),
            "minimum_cosine_similarity": round(min(ordered), 4),
            "p90_cosine_similarity": round(float(np.percentile(ordered, 90)), 4),
            "pairs_at_or_above_0_90": sum(value >= 0.90 for value in ordered),
            "pairs_at_or_above_0_80": sum(value >= 0.80 for value in ordered),
        }
        account_summaries.append(summary)
        pair_rows = sorted(
            account_pair_posts[(key_a, key_b)],
            key=lambda item: item["cosine_similarity"],
            reverse=True,
        )
        top_pairs.append({
            "account_a": summary["account_a"],
            "account_a_id": key_a[1],
            "account_b": summary["account_b"],
            "account_b_id": key_b[1],
            "top_post_pairs": pair_rows[:top_n],
        })

    account_summaries.sort(
        key=lambda item: (-item["mean_cosine_similarity"], -item["maximum_cosine_similarity"])
    )
    top_pairs.sort(key=lambda item: (item["account_a_id"], item["account_b_id"]))

    return {
        "available": True,
        "method": "multilingual Sentence Transformers cosine similarity",
        "model": MODEL_NAME,
        "posts_embedded": len(usable_posts),
        "cross_account_post_pairs_compared": len(all_post_pair_scores),
        "classification_threshold": None,
        "used_for_detection_score": False,
        "note": (
            "Exploratory calibration only. Pair-wise distributions and examples are "
            "provided for inspection. No semantic threshold, ground-truth label, or "
            "coordination decision is applied. Semantic scores do not affect detection."
        ),
        "account_pair_summary": account_summaries,
        "top_post_pairs_by_account_pair": top_pairs,
        "all_post_pairs": all_post_pair_scores,
    }



def build_account_relationship_graph(posts: list[dict], account_pairs: list[dict]) -> dict:
    """Build dashboard-ready account nodes and evidence-backed relationship edges."""
    nodes_by_key = {}
    for post in posts:
        key = account_identity(post)
        if key is None:
            continue
        node_id = f"{key[0]}:{key[1]}"
        node = nodes_by_key.setdefault(node_id, {
            "id": node_id,
            "platform": key[0],
            "account_id": key[1],
            "username": post.get("username"),
            "post_count": 0,
            "first_seen": post.get("published_at"),
            "last_seen": post.get("published_at"),
        })
        node["post_count"] += 1
        timestamp = post.get("published_at")
        if timestamp:
            if not node.get("first_seen") or str(timestamp) < str(node["first_seen"]):
                node["first_seen"] = timestamp
            if not node.get("last_seen") or str(timestamp) > str(node["last_seen"]):
                node["last_seen"] = timestamp
        if not node.get("username") and post.get("username"):
            node["username"] = post.get("username")

    edges = []
    for index, pair in enumerate(account_pairs, start=1):
        source = f"{pair['platform_a']}:{pair['account_a_id']}"
        target = f"{pair['platform_b']}:{pair['account_b_id']}"
        edges.append({
            "id": f"edge-{index}",
            "source": source,
            "target": target,
            "score": pair["coordination_indicator_score"],
            "level": pair["indicator_level"],
            "similar_post_pairs": pair["similar_post_pair_count"],
            "evidence_post_pairs": pair["evidence_post_pair_count"],
            "temporally_correlated_pairs": pair["temporally_correlated_pair_count"],
            "shared_hashtags": pair["shared_hashtags"],
            "shared_outbound_urls": pair["shared_outbound_urls"],
            "shared_keywords": pair["shared_keywords"],
            "score_components": pair["score_components"],
        })

    return {
        "schema": "socialwatch.account_relationship_graph.v1",
        "description": "Account relationship graph; edges represent observed evidence, not proof of common control.",
        "nodes": sorted(nodes_by_key.values(), key=lambda item: item["id"]),
        "edges": edges,
    }


def export_graphml(graph: dict, path: Path) -> None:
    """Write a GraphML file that can be opened in Gephi or yEd."""
    namespace = "http://graphml.graphdrawing.org/xmlns"
    root = Element("{http://graphml.graphdrawing.org/xmlns}graphml")
    key_specs = [
        ("platform", "node", "platform", "string"),
        ("username", "node", "username", "string"),
        ("post_count", "node", "post_count", "int"),
        ("score", "edge", "score", "double"),
        ("level", "edge", "level", "string"),
        ("similar_post_pairs", "edge", "similar_post_pairs", "int"),
        ("evidence_post_pairs", "edge", "evidence_post_pairs", "int"),
        ("temporally_correlated_pairs", "edge", "temporally_correlated_pairs", "int"),
        ("shared_keywords", "edge", "shared_keywords", "string"),
        ("shared_hashtags", "edge", "shared_hashtags", "string"),
        ("shared_outbound_urls", "edge", "shared_outbound_urls", "string"),
    ]
    for key_id, scope, attr_name, attr_type in key_specs:
        SubElement(root, f"{{{namespace}}}key", {"id": key_id, "for": scope, "attr.name": attr_name, "attr.type": attr_type})
    graph_element = SubElement(root, f"{{{namespace}}}graph", {"id": "SocialWatch", "edgedefault": "undirected"})
    for node in graph["nodes"]:
        element = SubElement(graph_element, f"{{{namespace}}}node", {"id": node["id"]})
        for key in ("platform", "username", "post_count"):
            value = node.get(key)
            if value is not None:
                SubElement(element, f"{{{namespace}}}data", {"key": key}).text = str(value)
    for edge in graph["edges"]:
        element = SubElement(graph_element, f"{{{namespace}}}edge", {
            "id": edge["id"], "source": edge["source"], "target": edge["target"]
        })
        values = {
            "score": edge["score"], "level": edge["level"],
            "similar_post_pairs": edge["similar_post_pairs"],
            "evidence_post_pairs": edge["evidence_post_pairs"],
            "temporally_correlated_pairs": edge["temporally_correlated_pairs"],
            "shared_keywords": ", ".join(edge["shared_keywords"]),
            "shared_hashtags": ", ".join(edge["shared_hashtags"]),
            "shared_outbound_urls": ", ".join(edge["shared_outbound_urls"]),
        }
        for key, value in values.items():
            SubElement(element, f"{{{namespace}}}data", {"key": key}).text = str(value)
    ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def export_results(result: dict, investigation_id: int) -> tuple[Path, Path, Path | None, Path, Path]:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = EXPORT_DIR / f"coordination_detection_investigation_{investigation_id}.json"
    csv_path = EXPORT_DIR / f"coordination_detection_investigation_{investigation_id}.csv"
    semantic_csv_path = None
    graph_json_path = EXPORT_DIR / f"coordination_relationship_graph_investigation_{investigation_id}.json"
    graphml_path = EXPORT_DIR / f"coordination_relationship_graph_investigation_{investigation_id}.graphml"
    graph = result.get("account_relationship_graph") or {"nodes": [], "edges": []}
    with graph_json_path.open("w", encoding="utf-8") as file:
        json.dump(graph, file, ensure_ascii=False, indent=2, default=str)
    export_graphml(graph, graphml_path)

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2, default=str)

    semantic = result.get("semantic_similarity")
    if semantic and semantic.get("available"):
        semantic_csv_path = EXPORT_DIR / f"coordination_semantic_pairs_investigation_{investigation_id}.csv"
        semantic_fields = [
            "account_a", "platform_a", "post_a_id", "published_at_a",
            "account_b", "platform_b", "post_b_id", "published_at_b",
            "cosine_similarity", "text_a", "text_b",
        ]
        with semantic_csv_path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=semantic_fields)
            writer.writeheader()
            for row in semantic.get("all_post_pairs", []):
                writer.writerow({key: row.get(key) for key in semantic_fields})

    fields = [
        "platform_a", "account_a_id", "account_a",
        "platform_b", "account_b_id", "account_b",
        "similar_post_pair_count", "temporally_correlated_pair_count",
        "shared_hashtags", "shared_outbound_urls", "shared_keywords",
        "coordination_indicator_score", "indicator_level",
        "score_components",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for pair in result["account_pairs"]:
            row = {key: pair.get(key) for key in fields}
            row["shared_hashtags"] = ", ".join(pair["shared_hashtags"])
            row["shared_outbound_urls"] = ", ".join(pair["shared_outbound_urls"])
            row["shared_keywords"] = ", ".join(pair["shared_keywords"])
            row["score_components"] = json.dumps(pair["score_components"])
            writer.writerow(row)

    return json_path, csv_path, semantic_csv_path, graph_json_path, graphml_path


def analyse_investigation(
    investigation_id: int,
    max_distance: int = DEFAULT_MAX_DISTANCE,
    time_window_minutes: int = 30,
    run_semantic_analysis: bool = False,
) -> dict:
    if investigation_id <= 0:
        raise ValueError("Investigation ID must be a positive integer.")
    if not 0 <= max_distance <= HASH_BITS:
        raise ValueError("Maximum Hamming distance must be between 0 and 64.")
    if time_window_minutes < 0:
        raise ValueError("Time window cannot be negative.")

    investigation, posts = load_investigation_posts(investigation_id)
    evidence = compare_cross_account_posts(posts, max_distance, time_window_minutes)
    account_pairs = aggregate_account_pairs(evidence)
    evaluation = evaluate_synthetic_ground_truth(posts, account_pairs)
    semantic_similarity = (
        analyse_semantic_similarity(posts)
        if run_semantic_analysis else None
    )

    return {
        "module": "SocialWatch Coordination Detection",
        "module_version": "0.1-mvp",
        "investigation": investigation,
        "parameters": {
            "simhash_max_hamming_distance": max_distance,
            "simhash_bits": HASH_BITS,
            "temporal_window_minutes": time_window_minutes,
        },
        "summary": {
            "posts_loaded": len(posts),
            "cross_account_evidence_pairs": len(evidence),
            "cross_account_simhash_similar_pairs": sum(
                1 for item in evidence if item["content_similar"]
            ),
            "cross_account_keyword_only_pairs": sum(
                1 for item in evidence
                if not item["content_similar"] and "shared_keywords" in item["signals"]
                and not item["shared_hashtags"] and not item["shared_outbound_urls"]
            ),
            "account_relationships_found": len(account_pairs),
            "high_indicator_relationships": sum(
                1 for item in account_pairs if item["indicator_level"] == "high"
            ),
            "moderate_indicator_relationships": sum(
                1 for item in account_pairs if item["indicator_level"] == "moderate"
            ),
            "low_indicator_relationships": sum(
                1 for item in account_pairs if item["indicator_level"] == "low"
            ),
        },
        "account_pairs": account_pairs,
        "account_relationship_graph": build_account_relationship_graph(posts, account_pairs),
        "post_pair_evidence": evidence,
        "semantic_similarity": semantic_similarity,
        "synthetic_ground_truth_evaluation": evaluation,
        "limitations": [
            "SimHash measures lexical fingerprint similarity, not semantic equivalence.",
            "The score is an explainable MVP prioritisation indicator, not a probability.",
            "Score weights are provisional and require calibration on a larger labelled dataset.",
            "Hashtags, outbound URLs and distinctive keywords are extracted from post text.",
            "Keyword overlap is a lightweight lexical signal, not semantic narrative matching.",
            "Optional semantic similarity is exploratory only and does not affect detection scores.",
            "Platform post permalinks are excluded from shared outbound URL evidence.",
            "Synthetic ground-truth metadata is used only for evaluation.",
            "Observed similarities do not prove common ownership, control or malicious intent.",
            "Pairwise comparison is O(n^2) and may need optimisation for large investigations.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect cross-account coordination indicators in a SocialWatch investigation."
    )
    parser.add_argument("--investigation-id", type=int, required=True)
    parser.add_argument("--max-distance", type=int, default=DEFAULT_MAX_DISTANCE)
    parser.add_argument("--time-window-minutes", type=int, default=30)
    parser.add_argument(
        "--semantic-analysis",
        action="store_true",
        help="Run exploratory multilingual semantic similarity analysis (does not affect scores).",
    )
    args = parser.parse_args()

    try:
        result = analyse_investigation(
            investigation_id=args.investigation_id,
            max_distance=args.max_distance,
            time_window_minutes=args.time_window_minutes,
            run_semantic_analysis=args.semantic_analysis,
        )
        json_path, csv_path, semantic_csv_path, graph_json_path, graphml_path = export_results(result, args.investigation_id)

        summary = result["summary"]
        print("\nSOCIALWATCH COORDINATION DETECTION")
        print("=" * 44)
        print(f"Investigation ID              : {args.investigation_id}")
        print(f"Posts loaded                  : {summary['posts_loaded']}")
        print(f"Cross-account evidence pairs  : {summary['cross_account_evidence_pairs']}")
        print(f"SimHash-similar post pairs    : {summary['cross_account_simhash_similar_pairs']}")
        print(f"Keyword-only evidence pairs  : {summary['cross_account_keyword_only_pairs']}")
        print(f"Account relationships found  : {summary['account_relationships_found']}")
        print(f"High indicator relationships  : {summary['high_indicator_relationships']}")
        print(f"Moderate indicator relations  : {summary['moderate_indicator_relationships']}")
        print(f"Low indicator relationships   : {summary['low_indicator_relationships']}")

        for pair in result["account_pairs"][:10]:
            print("\n--------------------------------------------")
            print(
                f"{pair['account_a']} <-> {pair['account_b']} "
                f"({pair['platform_a']} / {pair['platform_b']})"
            )
            print(
                f"Score: {pair['coordination_indicator_score']} "
                f"({pair['indicator_level']})"
            )
            print(f"Similar post pairs: {pair['similar_post_pair_count']}")
            print(
                "Temporally correlated pairs: "
                f"{pair['temporally_correlated_pair_count']}"
            )
            print(f"Shared hashtags: {pair['shared_hashtags']}")
            print(f"Shared outbound URLs: {pair['shared_outbound_urls']}")
            print(f"Shared keywords: {pair['shared_keywords']}")

        semantic = result.get("semantic_similarity")
        if semantic is not None:
            print("\nSEMANTIC NARRATIVE SIMILARITY (EXPLORATORY)")
            print("------------------------------------------")
            if semantic.get("available"):
                print(f"Model: {semantic['model']}")
                print(f"Posts embedded: {semantic['posts_embedded']}")
                print(f"Cross-account post pairs compared: {semantic['cross_account_post_pairs_compared']}")
                print("No threshold applied; semantic scores do not affect coordination scoring.")
                print("Account-pair similarity distributions:")
                for item in semantic["account_pair_summary"]:
                    print(
                        f"{item['account_a']} <-> {item['account_b']}: "
                        f"n={item['cross_account_post_pairs_compared']}, "
                        f"min={item['minimum_cosine_similarity']}, "
                        f"median={item['median_cosine_similarity']}, "
                        f"mean={item['mean_cosine_similarity']}, "
                        f"p90={item['p90_cosine_similarity']}, "
                        f"max={item['maximum_cosine_similarity']}, "
                        f">=0.90:{item['pairs_at_or_above_0_90']}"
                    )
                print("Top post-pair examples per account pair:")
                for group in semantic["top_post_pairs_by_account_pair"]:
                    print(
                        f"\n{group['account_a']} <-> {group['account_b']} "
                        f"(top {len(group['top_post_pairs'])}):"
                    )
                    for item in group["top_post_pairs"]:
                        text_a = (item.get("text_a") or "").replace("\n", " ")[:160]
                        text_b = (item.get("text_b") or "").replace("\n", " ")[:160]
                        print(
                            f"  cosine={item['cosine_similarity']} "
                            f"posts={item['post_a_id']}/{item['post_b_id']}"
                        )
                        print(f"    A: {text_a}")
                        print(f"    B: {text_b}")
            else:
                print(semantic.get("reason", "Semantic analysis unavailable."))

        evaluation = result["synthetic_ground_truth_evaluation"]
        print("\nSYNTHETIC GROUND-TRUTH EVALUATION")
        print("--------------------------------")
        if evaluation.get("available"):
            print(f"Evaluated account pairs: {evaluation['evaluated_account_pairs']}")
            print(f"TP={evaluation['true_positive']} FP={evaluation['false_positive']}")
            print(f"FN={evaluation['false_negative']} TN={evaluation['true_negative']}")
            print(f"Precision: {evaluation['precision']}")
            print(f"Recall   : {evaluation['recall']}")
            print("Ground-truth labels were not used by the detector.")
        else:
            print(evaluation.get("reason", "Evaluation unavailable."))

        print("\nEXPORTS")
        print("-------")
        print(f"JSON: {json_path}")
        print(f"CSV : {csv_path}")
        if semantic_csv_path:
            print(f"Semantic pairs CSV: {semantic_csv_path}")
        print(f"Relationship graph JSON: {graph_json_path}")
        print(f"Relationship graph GraphML: {graphml_path}")
        print(f"Graph nodes: {len(result['account_relationship_graph']['nodes'])}")
        print(f"Graph edges: {len(result['account_relationship_graph']['edges'])}")
        return 0

    except (ValueError, OSError) as error:
        print(f"Coordination Detection error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
