
import sys
import runpy
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from processing.simhash_engine import compare_texts

# Load experiment script
experiment = runpy.run_path(
    str(PROJECT_ROOT / "detection" / "compare_simhash_features.py")
)

pairs = experiment["TEST_PAIRS"]
calculate_distance = experiment["calculate_distance"]

# Get Configuration C feature generator
configuration_c = experiment["CONFIGURATIONS"][
    "C_WORD_AND_CHAR_NGRAMS"
]

mismatches = []

for pair_id, pair in enumerate(pairs, start=1):

    language, label, text_a, text_b = pair

    # Generate Configuration C features
    features_a = configuration_c(text_a)
    features_b = configuration_c(text_b)

    # Calculate experimental Hamming distance
    experiment_distance = calculate_distance(
        features_a,
        features_b
    )

    # Calculate production Hamming distance
    production_result = compare_texts(text_a, text_b)
    production_distance = production_result["hamming_distance"]

    if experiment_distance != production_distance:
        mismatches.append({
            "id": pair_id,
            "language": language,
            "label": label,
            "experiment": experiment_distance,
            "production": production_distance
        })

print("\nSIMHASH PRODUCTION VERIFICATION")
print("=" * 45)
print(f"Pairs checked: {len(pairs)}")
print(f"Mismatches: {len(mismatches)}")

for item in mismatches:
    print(item)

if not mismatches:
    print("\nPASS: All experiment distances match production.")
else:
    print("\nFAIL: Experiment and production differ.")
