"""
SocialWatch - Local CV holdout dataset builder.

Uses existing files in sample_data/cv_holdout/originals.
Does not download, delete, or overwrite original photographs.

Creates:
- Two controlled variants per original in transformed/
- image_manifest.csv
- ground_truth.json

Run from the SocialWatch project root:
    python tests/build_local_cv_holdout.py
"""

import csv
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "sample_data" / "cv_holdout"
ORIGINALS = DATASET / "originals"
TRANSFORMED = DATASET / "transformed"
MANIFEST_PATH = DATASET / "image_manifest.csv"
GROUND_TRUTH_PATH = DATASET / "ground_truth.json"


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_variants(source_path, source_id):
    with Image.open(source_path) as opened:
        original = ImageOps.exif_transpose(opened).convert("RGB")

    width, height = original.size
    created = []

    # Variant 1: resize to 75% and recompress.
    resized = original.copy()
    resized.thumbnail((max(1, int(width * 0.75)),
                       max(1, int(height * 0.75))))
    resize_path = TRANSFORMED / f"{source_id}_resize_compress.jpg"
    resized.save(resize_path, "JPEG", quality=68, optimize=True)
    created.append(("resize_compress", resize_path))

    # Variant 2: centre crop 90%, adjust brightness, and recompress.
    left = int(width * 0.05)
    top = int(height * 0.05)
    right = max(left + 1, int(width * 0.95))
    bottom = max(top + 1, int(height * 0.95))
    cropped = original.crop((left, top, right, bottom))
    cropped = ImageEnhance.Brightness(cropped).enhance(1.12)
    crop_path = TRANSFORMED / f"{source_id}_crop_brightness.jpg"
    cropped.save(crop_path, "JPEG", quality=82, optimize=True)
    created.append(("crop_brightness", crop_path))

    return created


def main():
    if not ORIGINALS.exists():
        raise FileNotFoundError(f"Originals folder not found: {ORIGINALS}")

    source_files = sorted(
        path for path in ORIGINALS.iterdir()
        if path.is_file()
    )

    if not source_files:
        raise RuntimeError(f"No source images found in {ORIGINALS}")

    TRANSFORMED.mkdir(parents=True, exist_ok=True)

    manifest_rows = []
    source_groups = {}
    errors = []
    image_counter = 0

    print("=" * 68)
    print("SOCIALWATCH - LOCAL CV HOLDOUT DATASET BUILDER")
    print("=" * 68)
    print(f"Existing originals found: {len(source_files)}")
    print("Original photographs will not be modified.")
    print("")

    for source_index, source_path in enumerate(source_files, start=1):
        source_id = f"SRC{source_index:03d}"

        try:
            with Image.open(source_path) as image:
                image.verify()
            with Image.open(source_path) as image:
                width, height = image.size
                image_format = image.format

            if image_format not in {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}:
                raise ValueError(f"Unsupported image format: {image_format}")

            if width < 100 or height < 100:
                raise ValueError(f"Image too small: {width}x{height}")

            variants = create_variants(source_path, source_id)
            image_records = [
                ("original", source_path),
                *variants,
            ]

            source_groups[source_id] = []

            for variant_name, image_path in image_records:
                image_counter += 1
                # Unique account IDs are intentional: the existing detector
                # excludes comparisons between images assigned to one account.
                account_id = f"CVIMG{image_counter:04d}"
                source_groups[source_id].append(account_id)

                with Image.open(image_path) as image:
                    normalized_width, normalized_height = image.size

                manifest_rows.append({
                    "account_id": account_id,
                    "image_path": str(image_path.resolve()),
                    "platform": "holdout",
                    "username": account_id,
                    "image_type": variant_name,
                    "source_id": source_id,
                    "variant": variant_name,
                    "original_filename": source_path.name,
                    "width": normalized_width,
                    "height": normalized_height,
                    "sha256": sha256_file(image_path),
                })

            print(f"+ {source_id}: {source_path.name} -> 3 images")

        except (OSError, ValueError, UnidentifiedImageError) as exc:
            errors.append({
                "source_file": source_path.name,
                "error": str(exc),
            })
            print(f"- Skipped {source_path.name}: {exc}")

    if not manifest_rows:
        raise RuntimeError("No valid images were added to the manifest.")

    columns = [
        "account_id", "image_path", "platform", "username", "image_type",
        "source_id", "variant", "original_filename", "width", "height",
        "sha256",
    ]

    with MANIFEST_PATH.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(manifest_rows)

    positive_pair_count = sum(
        len(account_ids) * (len(account_ids) - 1) // 2
        for account_ids in source_groups.values()
    )
    total_pair_count = len(manifest_rows) * (len(manifest_rows) - 1) // 2
    negative_pair_count = total_pair_count - positive_pair_count

    ground_truth = {
        "dataset": "SocialWatch local CV holdout",
        "source": "Existing local originals; variants generated locally",
        "label_definition": (
            "Positive: two image files originate from the same source "
            "photograph. Negative: files originate from different source "
            "photographs. Similar-subject negatives should be manually "
            "reviewed and tagged separately in a future hard-negative set."
        ),
        "original_image_count": len(source_groups),
        "image_file_count": len(manifest_rows),
        "source_image_groups": source_groups,
        "positive_pair_count": positive_pair_count,
        "negative_pair_count": negative_pair_count,
        "total_pair_count": total_pair_count,
        "errors": errors,
        "notes": [
            "Each manifest row has a unique synthetic account_id so the "
            "current cross-account comparison engine evaluates every pair.",
            "These synthetic account IDs are for evaluation only, not real "
            "social-media accounts.",
            "Ground truth is based on source-image lineage, not visual "
            "similarity scores.",
            "The dataset is a controlled pilot and is not a real-world "
            "performance benchmark."
        ]
    }

    GROUND_TRUTH_PATH.write_text(
        json.dumps(ground_truth, indent=2),
        encoding="utf-8"
    )

    print("")
    print("=" * 68)
    print(f"Originals accepted: {len(source_groups)}")
    print(f"Total images: {len(manifest_rows)}")
    print(f"Positive pairs: {positive_pair_count}")
    print(f"Negative pairs: {negative_pair_count}")
    print(f"All possible pairs: {total_pair_count}")
    print(f"Manifest: {MANIFEST_PATH}")
    print(f"Ground truth: {GROUND_TRUTH_PATH}")
    print(f"Errors: {len(errors)}")
    print("=" * 68)


if __name__ == "__main__":
    main()
