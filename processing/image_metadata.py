"""
SocialWatch - Image Metadata Intelligence

Reads the Telegram CV image manifest and extracts image metadata without
modifying source images.

Run from the SocialWatch project root:
    python -m processing.image_metadata

Optional:
    python -m processing.image_metadata --manifest sample_data/telegram_cv/image_manifest.csv
    python -m processing.image_metadata --output-dir exports/image_metadata

Dependencies:
    pip install Pillow

Notes:
- EXIF metadata may be absent because platforms such as Telegram can strip it.
- Missing or inconsistent metadata is an investigative indicator, not proof
  that an image has been manipulated.
- The script never writes to source image files.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ExifTags
except ImportError:
    print("ERROR: Pillow is required. Install it with: pip install Pillow")
    raise SystemExit(1)


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = BASE_DIR / "sample_data" / "telegram_cv" / "image_manifest.csv"
DEFAULT_OUTPUT_DIR = BASE_DIR / "exports" / "image_metadata"

TAG_NAMES = ExifTags.TAGS
GPS_TAG_NAMES = ExifTags.GPSTAGS

DATETIME_TAGS = (
    "DateTimeOriginal",
    "DateTimeDigitized",
    "DateTime",
)


def json_safe(value: Any) -> Any:
    """Convert Pillow/EXIF values into JSON-serialisable Python values."""
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (tuple, list)):
        return [json_safe(item) for item in value]
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        denominator = value.denominator
        if denominator == 0:
            return None
        return value.numerator / denominator
    try:
        return str(value)
    except Exception:
        return None


def rational_to_float(value: Any) -> float | None:
    try:
        if hasattr(value, "numerator") and hasattr(value, "denominator"):
            if value.denominator == 0:
                return None
            return float(value.numerator) / float(value.denominator)
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def dms_to_decimal(values: Any, reference: Any) -> float | None:
    """Convert EXIF GPS degrees/minutes/seconds to signed decimal degrees."""
    try:
        degrees = rational_to_float(values[0])
        minutes = rational_to_float(values[1])
        seconds = rational_to_float(values[2])
        if degrees is None or minutes is None or seconds is None:
            return None
        decimal = degrees + minutes / 60.0 + seconds / 3600.0
        ref = str(reference).upper()
        if ref in ("S", "W"):
            decimal *= -1
        return round(decimal, 8)
    except (IndexError, TypeError):
        return None


def extract_gps(exif: Any) -> dict[str, Any]:
    gps_result = {
        "gps_present": False,
        "gps_latitude": None,
        "gps_longitude": None,
        "gps_altitude_m": None,
        "gps_timestamp": None,
        "gps_processing_method": None,
        "gps_status": "ABSENT",
    }

    if not exif:
        return gps_result

    try:
        gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
    except Exception:
        gps_ifd = {}

    if not gps_ifd:
        # Fallback for Pillow versions exposing GPSInfo in the main EXIF map.
        try:
            raw = exif.get(34853)
            if isinstance(raw, dict):
                gps_ifd = raw
        except Exception:
            gps_ifd = {}

    if not gps_ifd:
        return gps_result

    gps = {GPS_TAG_NAMES.get(key, str(key)): value for key, value in gps_ifd.items()}
    gps_result["gps_present"] = True

    lat = dms_to_decimal(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef", "N"))
    lon = dms_to_decimal(gps.get("GPSLongitude"), gps.get("GPSLongitudeRef", "E"))
    gps_result["gps_latitude"] = lat
    gps_result["gps_longitude"] = lon

    altitude = rational_to_float(gps.get("GPSAltitude"))
    if altitude is not None:
        if gps.get("GPSAltitudeRef") in (1, b"\x01"):
            altitude *= -1
        gps_result["gps_altitude_m"] = round(altitude, 3)

    gps_date = gps.get("GPSDateStamp")
    gps_time = gps.get("GPSTimeStamp")
    if gps_date and gps_time:
        try:
            h, m, s = [rational_to_float(x) for x in gps_time]
            if h is not None and m is not None and s is not None:
                gps_result["gps_timestamp"] = (
                    f"{gps_date}T{int(h):02d}:{int(m):02d}:{int(s):02d}Z"
                )
        except (TypeError, ValueError):
            pass

    processing_method = gps.get("GPSProcessingMethod")
    if isinstance(processing_method, bytes):
        processing_method = processing_method.decode("utf-8", errors="replace")
        processing_method = processing_method.replace("ASCII\\x00\\x00\\x00", "")
    gps_result["gps_processing_method"] = json_safe(processing_method)

    if lat is not None and lon is not None:
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            gps_result["gps_status"] = "COORDINATES_AVAILABLE"
        else:
            gps_result["gps_status"] = "COORDINATES_OUT_OF_RANGE"
    else:
        gps_result["gps_status"] = "GPS_TAGS_INCOMPLETE"

    return gps_result


def parse_exif_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def resolve_path(raw_path: str, project_root: Path) -> Path:
    path = Path(raw_path.strip().strip('"'))
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def extract_one(row: dict[str, str], row_number: int, project_root: Path) -> dict[str, Any]:
    raw_path = (row.get("image_path") or "").strip()
    path = resolve_path(raw_path, project_root) if raw_path else None

    result: dict[str, Any] = {
        "manifest_row": row_number,
        "image_path": str(path) if path else raw_path,
        "account_id": (row.get("account_id") or "").strip(),
        "username": (row.get("username") or "").strip(),
        "platform": (row.get("platform") or "").strip(),
        "message_id": (row.get("message_id") or "").strip(),
        "published_at": (row.get("published_at") or "").strip(),
        "post_url": (row.get("post_url") or "").strip(),
        "file_exists": False,
        "file_size_bytes": None,
        "image_format": None,
        "image_mode": None,
        "width": None,
        "height": None,
        "aspect_ratio": None,
        "exif_present": False,
        "exif_tag_count": 0,
        "camera_make": None,
        "camera_model": None,
        "software": None,
        "datetime_original": None,
        "datetime_digitized": None,
        "datetime_modified": None,
        "orientation": None,
        "lens_model": None,
        "focal_length_mm": None,
        "iso": None,
        "exposure_time": None,
        "f_number": None,
        "flash": None,
        "gps_present": False,
        "gps_latitude": None,
        "gps_longitude": None,
        "gps_altitude_m": None,
        "gps_timestamp": None,
        "gps_processing_method": None,
        "gps_status": "ABSENT",
        "metadata_flags": [],
        "analysis_status": "",
        "error": "",
    }

    if not raw_path:
        result["analysis_status"] = "MISSING_PATH"
        result["error"] = "Manifest image_path is blank"
        result["metadata_flags"].append("MISSING_IMAGE_PATH")
        return result

    if not path.exists() or not path.is_file():
        result["analysis_status"] = "FILE_NOT_FOUND"
        result["error"] = "Image file does not exist or is not a regular file"
        result["metadata_flags"].append("IMAGE_FILE_UNAVAILABLE")
        return result

    result["file_exists"] = True
    result["file_size_bytes"] = path.stat().st_size

    try:
        with Image.open(path) as image:
            result["image_format"] = image.format
            result["image_mode"] = image.mode
            result["width"], result["height"] = image.size
            if image.height:
                result["aspect_ratio"] = round(image.width / image.height, 5)

            exif = image.getexif()
            result["exif_present"] = bool(exif)
            result["exif_tag_count"] = len(exif)

            decoded = {TAG_NAMES.get(tag, str(tag)): value for tag, value in exif.items()}

            result["camera_make"] = json_safe(decoded.get("Make"))
            result["camera_model"] = json_safe(decoded.get("Model"))
            result["software"] = json_safe(decoded.get("Software"))
            result["datetime_original"] = json_safe(decoded.get("DateTimeOriginal"))
            result["datetime_digitized"] = json_safe(decoded.get("DateTimeDigitized"))
            result["datetime_modified"] = json_safe(decoded.get("DateTime"))
            result["orientation"] = json_safe(decoded.get("Orientation"))
            result["lens_model"] = json_safe(decoded.get("LensModel"))
            result["focal_length_mm"] = rational_to_float(decoded.get("FocalLength"))
            result["iso"] = json_safe(decoded.get("ISOSpeedRatings", decoded.get("PhotographicSensitivity")))
            result["exposure_time"] = json_safe(decoded.get("ExposureTime"))
            result["f_number"] = rational_to_float(decoded.get("FNumber"))
            result["flash"] = json_safe(decoded.get("Flash"))

            gps = extract_gps(exif)
            result.update(gps)

        flags: list[str] = []
        if not result["exif_present"]:
            flags.append("NO_EXIF_METADATA")
        if not result["datetime_original"] and not result["datetime_digitized"] and not result["datetime_modified"]:
            flags.append("NO_EXIF_TIMESTAMP")
        if result["gps_present"] and result["gps_status"] != "COORDINATES_AVAILABLE":
            flags.append("INCOMPLETE_OR_INVALID_GPS")
        if result["exif_present"] and not result["camera_make"] and not result["camera_model"]:
            flags.append("NO_CAMERA_IDENTIFICATION")
        if result["software"]:
            flags.append("SOFTWARE_TAG_PRESENT")

        capture_value = result["datetime_original"] or result["datetime_digitized"]
        capture_dt = parse_exif_datetime(capture_value)
        published_dt = parse_exif_datetime(result["published_at"])
        if capture_dt and published_dt:
            delta_seconds = abs((capture_dt - published_dt).total_seconds())
            result["capture_vs_published_delta_seconds"] = int(delta_seconds)
            if delta_seconds > 7 * 24 * 60 * 60:
                flags.append("CAPTURE_TIME_DIFFERS_FROM_POST_TIME_OVER_7_DAYS")
        else:
            result["capture_vs_published_delta_seconds"] = None

        result["metadata_flags"] = flags
        result["analysis_status"] = "OK"

    except Exception as exc:
        result["analysis_status"] = "READ_ERROR"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["metadata_flags"] = ["IMAGE_METADATA_READ_ERROR"]

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract metadata from SocialWatch image manifest.")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST), help="Path to image_manifest.csv")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Directory for CSV and JSON exports")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.is_absolute():
        manifest_path = (BASE_DIR / manifest_path).resolve()
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = (BASE_DIR / output_dir).resolve()

    if not manifest_path.exists():
        print(f"ERROR: Manifest not found: {manifest_path}")
        return 1

    try:
        with manifest_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            columns = reader.fieldnames or []
    except Exception as exc:
        print(f"ERROR: Could not read manifest: {type(exc).__name__}: {exc}")
        return 1

    required = {"image_path", "account_id"}
    missing = required - set(columns)
    if missing:
        print("ERROR: Manifest is missing required columns:", ", ".join(sorted(missing)))
        print("Columns found:", ", ".join(columns))
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    records = [
        extract_one(row, index, BASE_DIR)
        for index, row in enumerate(rows, start=2)
    ]

    status_counts = Counter(record["analysis_status"] for record in records)
    flag_counts = Counter(
        flag
        for record in records
        for flag in record.get("metadata_flags", [])
    )
    gps_count = sum(1 for record in records if record.get("gps_status") == "COORDINATES_AVAILABLE")
    exif_count = sum(1 for record in records if record.get("exif_present"))
    camera_count = sum(1 for record in records if record.get("camera_make") or record.get("camera_model"))
    software_count = sum(1 for record in records if record.get("software"))

    channel_summary: dict[str, dict[str, int]] = {}
    for record in records:
        channel = record.get("username") or "UNKNOWN"
        summary = channel_summary.setdefault(channel, {
            "images": 0,
            "exif_present": 0,
            "gps_coordinates_available": 0,
            "analysis_errors": 0,
        })
        summary["images"] += 1
        summary["exif_present"] += int(bool(record.get("exif_present")))
        summary["gps_coordinates_available"] += int(record.get("gps_status") == "COORDINATES_AVAILABLE")
        summary["analysis_errors"] += int(record.get("analysis_status") != "OK")

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": str(manifest_path),
        "total_manifest_rows": len(rows),
        "analysis_status_counts": dict(status_counts),
        "summary": {
            "images_with_exif": exif_count,
            "images_without_exif": len(records) - exif_count,
            "images_with_camera_identification": camera_count,
            "images_with_software_tag": software_count,
            "images_with_gps_coordinates": gps_count,
            "images_with_metadata_flags": sum(bool(r.get("metadata_flags")) for r in records),
        },
        "metadata_flag_counts": dict(flag_counts),
        "channel_summary": channel_summary,
        "interpretation_note": (
            "Metadata absence or inconsistency is an investigative indicator only. "
            "It does not establish image manipulation. Platforms may remove or alter metadata."
        ),
    }

    csv_path = output_dir / "image_metadata.csv"
    json_path = output_dir / "image_metadata_report.json"

    # Flatten flags for convenient filtering in spreadsheets.
    csv_records = []
    for record in records:
        flattened = dict(record)
        flattened["metadata_flags"] = ";".join(record.get("metadata_flags", []))
        csv_records.append(flattened)

    fieldnames = list(csv_records[0].keys()) if csv_records else [
        "manifest_row", "image_path", "account_id", "username", "analysis_status", "error"
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(csv_records)

    with json_path.open("w", encoding="utf-8") as handle:
        json.dump({"report": report, "images": records}, handle, indent=2, ensure_ascii=False)

    print("\n" + "=" * 62)
    print("SOCIALWATCH - IMAGE METADATA INTELLIGENCE")
    print("=" * 62)
    print(f"Manifest rows:                  {len(rows)}")
    print(f"Successfully analysed:          {status_counts.get('OK', 0)}")
    print(f"Read errors:                    {status_counts.get('READ_ERROR', 0)}")
    print(f"Missing/unavailable files:      {status_counts.get('FILE_NOT_FOUND', 0) + status_counts.get('MISSING_PATH', 0)}")
    print(f"Images with EXIF:               {exif_count}")
    print(f"Images without EXIF:            {len(records) - exif_count}")
    print(f"Images with camera details:     {camera_count}")
    print(f"Images with software tag:       {software_count}")
    print(f"Images with GPS coordinates:    {gps_count}")
    print("\nMetadata indicators:")
    for flag, count in sorted(flag_counts.items()):
        print(f"  {flag}: {count}")
    print("\nChannel summary:")
    for channel, summary in sorted(channel_summary.items()):
        print(
            f"  {channel}: images={summary['images']}, "
            f"EXIF={summary['exif_present']}, "
            f"GPS={summary['gps_coordinates_available']}, "
            f"errors={summary['analysis_errors']}"
        )
    print("\nReports:")
    print(f"  {csv_path}")
    print(f"  {json_path}")
    print("=" * 62)
    print("NOTE: Missing metadata is not proof of image manipulation.")

    return 0 if status_counts.get("READ_ERROR", 0) == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
