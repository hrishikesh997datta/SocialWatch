import sys
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.synthetic_generator import generate_demo_data

start = date(2026, 12, 1)
end = date(2026, 12, 10)

# Generate twice using identical inputs.
run1 = generate_demo_data("Acme Bank", start, end, seed=42)
run2 = generate_demo_data("Acme Bank", start, end, seed=42)

# Generate using a different topic.
run3 = generate_demo_data("Bank Investigation", start, end, seed=42)

ids1 = [post["external_post_id"] for post in run1["posts"]]
ids2 = [post["external_post_id"] for post in run2["posts"]]
ids3 = [post["external_post_id"] for post in run3["posts"]]

print("Posts generated:", len(run1["posts"]))
print("Identical inputs produce identical IDs:", ids1 == ids2)
print("Different topics produce different IDs:", set(ids1).isdisjoint(set(ids3)))
print("IDs unique within first run:", len(ids1) == len(set(ids1)))