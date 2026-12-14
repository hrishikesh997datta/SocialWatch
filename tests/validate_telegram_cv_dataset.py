"""
Validate the SocialWatch Telegram Computer Vision image collection.

Run from D:\SocialWatch:
    python tests\validate_telegram_cv_dataset.py

The script does not modify source images. It reads image_manifest.csv,
checks file existence/size/readability, computes SHA-256 hashes, detects
byte-identical files, and writes validation reports.
"""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("ERROR: Pillow is not installed.")
    print("Install it with: pip install Pillow")
    sys.exit(1)


BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = BASE_DIR / "sample_data" / "telegram_cv" / "image_manifest.csv"
OUTPUT_DIR = BASE_DIR / "exports" / "telegram_cv_validation"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_image_path(raw_path: str) -> Path:
    path = Path(raw_path.strip().strip('"'))
    if not path.is_absolute():
        path = BASE_DIR / path
    return path.resolve()


def main() -> int:
    if not MANIFEST_PATH.exists():
        print(f"ERROR: Manifest not found: {MANIFEST_PATH}")
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        required = {"image_path", "account_id"}
        missing = required - set(fieldnames)
        if missing:
            print("ERROR: Manifest is missing required columns:", ", ".join(sorted(missing)))
            print("Columns found:", ", ".join(fieldnames))
            return 1
        rows = list(reader)

    results = []
    channel_counts = Counter()
    status_counts = Counter()
    hashes_to_paths = defaultdict(list)
    total_bytes = 0

    for index, row in enumerate(rows, start=2):
        raw_path = row.get("image_path", "")
        account_id = (row.get("account_id") or "").strip()
        username = (row.get("username") or "").strip()
        image_path = resolve_image_path(raw_path) if raw_path else None

        record = {
            "manifest_row": index,
            "image_path": str(image_path) if image_path else raw_path,
            "account_id": account_id,
            "username": username,
            "status": "",
            "file_size_bytes": 0,
            "format": "",
            "width": "",
            "height": "",
            "sha256": "",
            "error": "",
        }

        if username:
            channel_counts[username] += 1

        if not raw_path:
            record["status"] = "MISSING_PATH"
            record["error"] = "image_path is blank"
        elif not image_path.exists():
            record["status"] = "FILE_NOT_FOUND"
            record["error"] = "File does not exist"
        elif not image_path.is_file():
            record["status"] = "NOT_A_FILE"
            record["error"] = "Path is not a regular file"
        else:
            size = image_path.stat().st_size
            record["file_size_bytes"] = size
            total_bytes += size

            if size == 0:
                record["status"] = "EMPTY_FILE"
                record["error"] = "File size is zero"
            else:
                try:
                    # verify() checks file structure without changing the file.
                    with Image.open(image_path) as img:
                        record["format"] = img.format or ""
                        record["width"], record["height"] = img.size
                        img.verify()

                    # Hash only successfully readable files.
                    digest = sha256_file(image_path)
                    record["sha256"] = digest
                    hashes_to_paths[digest].append(str(image_path))
                    record["status"] = "OK"
                except Exception as exc:
                    record["status"] = "CORRUPT_OR_UNSUPPORTED"
                    record["error"] = f"{type(exc).__name__}: {exc}"

        status_counts[record["status"]] += 1
        results.append(record)

    duplicate_groups = [
        {"sha256": digest, "count": len(paths), "paths": paths}
        for digest, paths in hashes_to_paths.items()
        if len(paths) > 1
    ]

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": str(MANIFEST_PATH),
        "manifest_rows": len(rows),
        "unique_account_ids": len({(r.get("account_id") or "").strip() for r in rows}),
        "unique_usernames": len({(r.get("username") or "").strip() for r in rows if (r.get("username") or "").strip()}),
        "total_file_bytes": total_bytes,
        "total_file_megabytes": round(total_bytes / (1024 * 1024), 2),
        "status_counts": dict(status_counts),
        "duplicate_sha256_groups": len(duplicate_groups),
        "duplicate_sha256_files_in_groups": sum(group["count"] for group in duplicate_groups),
        "username_image_counts": dict(channel_counts),
        "duplicate_groups": duplicate_groups,
    }

    csv_path = OUTPUT_DIR / "image_validation.csv"
    json_path = OUTPUT_DIR / "validation_report.json"

    output_fields = [
        "manifest_row", "image_path", "account_id", "username", "status",
        "file_size_bytes", "format", "width", "height", "sha256", "error"
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields)
        writer.writeheader()
        writer.writerows(results)

    with json_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)

    print("\n" + "=" * 58)
    print("SOCIALWATCH - TELEGRAM CV DATASET VALIDATION")
    print("=" * 58)
    print(f"Manifest rows:              {len(rows)}")
    print(f"Readable images:             {status_counts.get('OK', 0)}")
    print(f"Missing files:               {status_counts.get('FILE_NOT_FOUND', 0)}")
    print(f"Empty files:                 {status_counts.get('EMPTY_FILE', 0)}")
    print(f"Corrupt/unsupported:         {status_counts.get('CORRUPT_OR_UNSUPPORTED', 0)}")
    print(f"Other path issues:           {sum(v for k, v in status_counts.items() if k not in {'OK', 'FILE_NOT_FOUND', 'EMPTY_FILE', 'CORRUPT_OR_UNSUPPORTED'})}")
    print(f"Duplicate SHA-256 groups:    {len(duplicate_groups)}")
    print(f"Total image data:            {report['total_file_megabytes']} MB")
    print("\nImages by channel:")
    for username, count in sorted(channel_counts.items()):
        print(f"  {username}: {count}")
    print("\nReports:")
    print(f"  {csv_path}")
    print(f"  {json_path}")
    print("=" * 58)

    if status_counts.get("OK", 0) == len(rows) and not duplicate_groups:
        print("RESULT: All manifest images are readable; no byte-identical duplicates found.")
    elif status_counts.get("OK", 0) == len(rows):
        print("RESULT: All manifest images are readable. Review duplicate SHA-256 groups.")
    else:
        print("RESULT: Review failed/unsupported rows in image_validation.csv before proceeding.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
