
import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
EXPORT_DIR = BASE_DIR / "exports"

results = {
    "json": {"passed": 0, "failed": 0},
    "csv": {"passed": 0, "failed": 0},
    "graphml": {"passed": 0, "failed": 0},
}

def check_json(path):
    with path.open("r", encoding="utf-8-sig") as file:
        json.load(file)

def check_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)

        if not header:
            raise ValueError("Missing CSV header")

        if len(header) != len(set(header)):
            raise ValueError("Duplicate CSV column names")

        for row_number, row in enumerate(reader, start=2):
            if len(row) != len(header):
                raise ValueError(
                    f"Row {row_number}: expected {len(header)} columns, "
                    f"found {len(row)}"
                )

def check_graphml(path):
    root = ET.parse(path).getroot()

    if not root.tag.endswith("graphml"):
        raise ValueError("Invalid GraphML root element")

def validate(extension, checker, category):
    for path in EXPORT_DIR.rglob(f"*{extension}"):
        try:
            if path.stat().st_size == 0:
                raise ValueError("Empty file")

            checker(path)
            results[category]["passed"] += 1
            print(f"PASS: {path.relative_to(BASE_DIR)}")

        except Exception as error:
            results[category]["failed"] += 1
            print(f"FAIL: {path.relative_to(BASE_DIR)} - {error}")

if __name__ == "__main__":
    validate(".json", check_json, "json")
    validate(".csv", check_csv, "csv")
    validate(".graphml", check_graphml, "graphml")

    print("\n========== EXPORT VALIDATION SUMMARY ==========")

    for category, counts in results.items():
        print(
            f"{category.upper()}: "
            f"{counts['passed']} passed, "
            f"{counts['failed']} failed"
        )
