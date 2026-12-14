"""
SocialWatch - Image Reuse Correlation

Correlates the EXISTING image_similarity_results.json output with the
Telegram image manifest. It does not calculate SHA-256, pHash, ORB or RANSAC
again and does not modify source images.

The parser follows the current SocialWatch image_similarity.py export schema:
top-level "matches" array; each match has image_a, image_b, account_a,
account_b, username_a, username_b, match_type, decision and metric fields.

Run from the SocialWatch project root:
    python -m processing.image_reuse_correlation

Optional:
    python -m processing.image_reuse_correlation --matches exports/image_similarity/image_similarity_results.json
    python -m processing.image_reuse_correlation --manifest sample_data/telegram_cv/image_manifest.csv

Outputs:
    exports/image_reuse_correlation/image_reuse_matches.csv
    exports/image_reuse_correlation/image_reuse_relationships.csv
    exports/image_reuse_correlation/image_reuse_report.json

Interpretation:
- VERIFIED_VISUAL_MATCH and EXACT_FILE_MATCH are engine decisions.
- PHASH_CANDIDATE_REQUIRES_REVIEW remains a candidate, not a verified match.
- Reuse is not proof of coordination, common ownership or malicious intent.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = BASE_DIR / "sample_data" / "telegram_cv" / "image_manifest.csv"
DEFAULT_MATCHES = BASE_DIR / "exports" / "image_similarity" / "image_similarity_results.json"
DEFAULT_OUTPUT_DIR = BASE_DIR / "exports" / "image_reuse_correlation"


def resolve_path(value: str, root: Path = BASE_DIR) -> str:
    if not value:
        return ""
    path = Path(str(value).strip().strip('"'))
    if not path.is_absolute():
        path = root / path
    return str(path.resolve())


def load_manifest(path: Path) -> tuple[dict[str, dict[str, str]], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        columns = set(reader.fieldnames or [])

    required = {"account_id", "image_path"}
    missing = required - columns
    if missing:
        raise ValueError("Manifest missing required columns: " + ", ".join(sorted(missing)))

    by_path: dict[str, dict[str, str]] = {}
    normalized_rows: list[dict[str, str]] = []

    for row in rows:
        image_path = resolve_path(row.get("image_path", ""))
        item = {
            **row,
            "image_path": image_path,
            "account_id": (row.get("account_id") or "").strip(),
            "username": (row.get("username") or "").strip(),
            "platform": (row.get("platform") or "Telegram").strip(),
            "message_id": (row.get("message_id") or "").strip(),
            "published_at": (row.get("published_at") or "").strip(),
            "post_url": (row.get("post_url") or "").strip(),
            "channel_title": (row.get("channel_title") or "").strip(),
            "channel_id": (row.get("channel_id") or "").strip(),
        }
        by_path[image_path.casefold()] = item
        normalized_rows.append(item)

    return by_path, normalized_rows


def load_similarity_results(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    with path.open("r", encoding="utf-8-sig") as handle:
        payload = json.load(handle)

    if not isinstance(payload, dict):
        raise ValueError("Similarity results must be a JSON object.")

    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise ValueError(
            "Similarity results do not contain the expected top-level 'matches' array."
        )

    invalid = [index for index, match in enumerate(matches, start=1) if not isinstance(match, dict)]
    if invalid:
        raise ValueError(f"Similarity results contain non-object match records at indexes: {invalid[:10]}")

    return payload, matches


def enrich_image(image_path: str, manifest_index: dict[str, dict[str, str]]) -> dict[str, Any]:
    resolved = resolve_path(image_path)
    record = manifest_index.get(resolved.casefold())

    if record is None:
        return {
            "image_path": resolved,
            "manifest_resolved": False,
            "account_id": "",
            "channel": "",
            "platform": "",
            "message_id": "",
            "published_at": "",
            "post_url": "",
        }

    return {
        "image_path": resolved,
        "manifest_resolved": True,
        "account_id": record["account_id"],
        "channel": record.get("username", ""),
        "platform": record.get("platform", ""),
        "message_id": record.get("message_id", ""),
        "published_at": record.get("published_at", ""),
        "post_url": record.get("post_url", ""),
    }


def correlate(
    matches: list[dict[str, Any]],
    manifest_index: dict[str, dict[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Counter[str]]:
    pair_rows: list[dict[str, Any]] = []
    relationship_evidence: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    counters: Counter[str] = Counter()
    seen_pairs: set[tuple[str, str]] = set()

    for index, match in enumerate(matches, start=1):
        image_a_raw = str(match.get("image_a") or "")
        image_b_raw = str(match.get("image_b") or "")

        if not image_a_raw or not image_b_raw:
            counters["missing_image_paths"] += 1
            continue

        image_a = enrich_image(image_a_raw, manifest_index)
        image_b = enrich_image(image_b_raw, manifest_index)

        if not image_a["manifest_resolved"] or not image_b["manifest_resolved"]:
            counters["unresolved_manifest_paths"] += 1
            continue

        if image_a["image_path"].casefold() == image_b["image_path"].casefold():
            counters["self_pairs_skipped"] += 1
            continue

        pair_key = tuple(sorted((image_a["image_path"].casefold(), image_b["image_path"].casefold())))
        if pair_key in seen_pairs:
            counters["duplicate_match_records_skipped"] += 1
            continue
        seen_pairs.add(pair_key)

        decision = str(match.get("decision") or "UNSPECIFIED")
        match_type = str(match.get("match_type") or "UNSPECIFIED")
        same_account = bool(
            image_a["account_id"] and image_a["account_id"] == image_b["account_id"]
        )
        same_channel = bool(
            image_a["channel"] and image_a["channel"] == image_b["channel"]
        )
        cross_channel = bool(
            image_a["channel"] and image_b["channel"] and not same_channel
        )

        row = {
            "match_record_id": index,
            "decision": decision,
            "match_type": match_type,
            "evidence_status": (
                "VERIFIED_BY_EXISTING_ENGINE"
                if decision in {"EXACT_FILE_MATCH", "VERIFIED_VISUAL_MATCH"}
                else "REQUIRES_ANALYST_REVIEW"
                if decision == "PHASH_CANDIDATE_REQUIRES_REVIEW"
                else "ENGINE_STATUS_UNSPECIFIED"
            ),
            "same_account": same_account,
            "same_channel": same_channel,
            "cross_channel": cross_channel,
            "account_a": match.get("account_a", image_a["account_id"]),
            "channel_a": match.get("username_a", image_a["channel"]),
            "platform_a": match.get("platform_a", image_a["platform"]),
            "image_a": image_a["image_path"],
            "message_id_a": image_a["message_id"],
            "published_at_a": image_a["published_at"],
            "post_url_a": image_a["post_url"],
            "account_b": match.get("account_b", image_b["account_id"]),
            "channel_b": match.get("username_b", image_b["channel"]),
            "platform_b": match.get("platform_b", image_b["platform"]),
            "image_b": image_b["image_path"],
            "message_id_b": image_b["message_id"],
            "published_at_b": image_b["published_at"],
            "post_url_b": image_b["post_url"],
            "exact_sha256_match": match.get("exact_sha256_match", False),
            "phash_distance": match.get("phash_distance"),
            "phash_bit_similarity": match.get("phash_bit_similarity"),
            "orb_keypoints_a": match.get("orb_keypoints_a"),
            "orb_keypoints_b": match.get("orb_keypoints_b"),
            "orb_good_matches": match.get("orb_good_matches"),
            "orb_ransac_inliers": match.get("orb_ransac_inliers"),
            "orb_inlier_ratio": match.get("orb_inlier_ratio"),
            "orb_keypoint_coverage": match.get("orb_keypoint_coverage"),
            "orb_geometric_match": match.get("orb_geometric_match"),
        }
        pair_rows.append(row)
        counters["resolved_match_pairs"] += 1
        counters[f"decision_{decision}"] += 1

        if cross_channel:
            counters["cross_channel_pairs"] += 1
        elif same_channel:
            counters["same_channel_pairs"] += 1

        account_a = str(row["account_a"] or image_a["account_id"])
        account_b = str(row["account_b"] or image_b["account_id"])
        if account_a and account_b and account_a != account_b:
            relationship_key = tuple(sorted((account_a, account_b)))
            relationship_evidence[relationship_key].append(row)

    relationship_rows: list[dict[str, Any]] = []
    for (account_a, account_b), evidence in sorted(relationship_evidence.items()):
        channel_a = set()
        channel_b = set()
        for row in evidence:
            if str(row["account_a"]) == account_a:
                if row["channel_a"]:
                    channel_a.add(str(row["channel_a"]))
                if row["channel_b"]:
                    channel_b.add(str(row["channel_b"]))
            else:
                if row["channel_b"]:
                    channel_a.add(str(row["channel_b"]))
                if row["channel_a"]:
                    channel_b.add(str(row["channel_a"]))

        decisions = Counter(row["decision"] for row in evidence)
        exact_count = sum(bool(row["exact_sha256_match"]) for row in evidence)
        verified_count = decisions.get("VERIFIED_VISUAL_MATCH", 0)
        review_count = decisions.get("PHASH_CANDIDATE_REQUIRES_REVIEW", 0)

        observed_times = [
            str(value)
            for row in evidence
            for value in (row["published_at_a"], row["published_at_b"])
            if value
        ]

        relationship_rows.append({
            "account_id_a": account_a,
            "channel_a": ";".join(sorted(channel_a)),
            "account_id_b": account_b,
            "channel_b": ";".join(sorted(channel_b)),
            "image_match_pairs": len(evidence),
            "exact_sha256_pairs": exact_count,
            "verified_visual_pairs": verified_count,
            "phash_review_candidates": review_count,
            "earliest_observed_post_time": min(observed_times, default=""),
            "latest_observed_post_time": max(observed_times, default=""),
            "relationship_interpretation": (
                "IMAGE_REUSE_EVIDENCE_ONLY_NOT_PROOF_OF_COORDINATION"
            ),
        })

    return pair_rows, relationship_rows, counters


def write_csv(path: Path, records: list[dict[str, Any]]) -> None:
    if not records:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0].keys()), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Correlate existing image similarity results with Telegram sources."
    )
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="Telegram image manifest CSV")
    parser.add_argument("--matches", default=str(DEFAULT_MATCHES), help="Existing image similarity JSON")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    matches_path = Path(args.matches)
    output_dir = Path(args.output_dir)

    if not manifest_path.is_absolute():
        manifest_path = (BASE_DIR / manifest_path).resolve()
    if not matches_path.is_absolute():
        matches_path = (BASE_DIR / matches_path).resolve()
    if not output_dir.is_absolute():
        output_dir = (BASE_DIR / output_dir).resolve()

    if not manifest_path.exists():
        print(f"ERROR: Manifest not found: {manifest_path}")
        return 1
    if not matches_path.exists():
        print(f"ERROR: Similarity results not found: {matches_path}")
        print("First run the existing image similarity engine against the live Telegram manifest.")
        print("Command:")
        print("  python -m processing.image_similarity --manifest sample_data/telegram_cv/image_manifest.csv")
        return 1

    try:
        manifest_index, manifest_rows = load_manifest(manifest_path)
        similarity_payload, matches = load_similarity_results(matches_path)
        pair_rows, relationship_rows, counters = correlate(matches, manifest_index)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    pair_csv = output_dir / "image_reuse_matches.csv"
    relationship_csv = output_dir / "image_reuse_relationships.csv"
    report_json = output_dir / "image_reuse_report.json"

    write_csv(pair_csv, pair_rows)
    write_csv(relationship_csv, relationship_rows)

    channel_counts = Counter(
        row.get("username", "") for row in manifest_rows if row.get("username")
    )
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest_path": str(manifest_path),
        "similarity_results_path": str(matches_path),
        "similarity_module": similarity_payload.get("module", ""),
        "images_in_manifest": len(manifest_rows),
        "images_processed_by_similarity_engine": similarity_payload.get("images_processed"),
        "similarity_matches_found": similarity_payload.get("matches_found", len(matches)),
        "similarity_errors": len(similarity_payload.get("errors", [])),
        "resolved_match_pairs": len(pair_rows),
        "cross_channel_match_pairs": counters.get("cross_channel_pairs", 0),
        "account_relationships_with_image_evidence": len(relationship_rows),
        "decision_counts": {
            key.removeprefix("decision_"): value
            for key, value in counters.items()
            if key.startswith("decision_")
        },
        "processing_counters": dict(counters),
        "channel_image_counts": dict(channel_counts),
        "interpretation_note": (
            "This module correlates the existing similarity-engine decisions with source metadata. "
            "It does not independently validate those matches. Image reuse may reflect ordinary "
            "redistribution and is not proof of coordination, common control or malicious intent."
        ),
        "outputs": {
            "matches_csv": str(pair_csv),
            "relationships_csv": str(relationship_csv),
        },
    }

    with report_json.open("w", encoding="utf-8") as handle:
        json.dump(
            {"report": report, "matches": pair_rows, "relationships": relationship_rows},
            handle,
            indent=2,
            ensure_ascii=False,
        )

    print("\n" + "=" * 68)
    print("SOCIALWATCH - IMAGE REUSE CORRELATION")
    print("=" * 68)
    print(f"Images in manifest:                    {len(manifest_rows)}")
    print(f"Images processed by similarity engine: {similarity_payload.get('images_processed', 'unknown')}")
    print(f"Similarity matches found:              {similarity_payload.get('matches_found', len(matches))}")
    print(f"Resolved match pairs:                  {len(pair_rows)}")
    print(f"Cross-channel match pairs:             {counters.get('cross_channel_pairs', 0)}")
    print(f"Account relationships with evidence:  {len(relationship_rows)}")
    print(f"Unresolved manifest paths:             {counters.get('unresolved_manifest_paths', 0)}")
    print(f"Matches missing image paths:           {counters.get('missing_image_paths', 0)}")
    print(f"Similarity engine errors:              {len(similarity_payload.get('errors', []))}")
    print("\nDecision counts:")
    for key, value in sorted(report["decision_counts"].items()):
        print(f"  {key}: {value}")
    print("\nOutputs:")
    print(f"  {pair_csv}")
    print(f"  {relationship_csv}")
    print(f"  {report_json}")
    print("=" * 68)
    print("NOTE: Image reuse evidence does not prove coordination.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
