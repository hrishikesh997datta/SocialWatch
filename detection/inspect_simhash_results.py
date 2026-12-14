
from detection.compare_simhash_features import (
    TEST_PAIRS,
    configuration_c,
    calculate_distance
)

THRESHOLD = 16

print("\nCONFIGURATION C - ERROR INSPECTION")
print("=" * 90)

false_positives = []
false_negatives = []

for pair_id, (language, label, text_a, text_b) in enumerate(
    TEST_PAIRS, start=1
):
    features_a = configuration_c(text_a)
    features_b = configuration_c(text_b)

    distance = calculate_distance(features_a, features_b)

    predicted = distance <= THRESHOLD
    actual = label == 1

    if predicted and not actual:
        false_positives.append(
            (pair_id, language, distance, text_a, text_b)
        )

    elif not predicted and actual:
        false_negatives.append(
            (pair_id, language, distance, text_a, text_b)
        )


def display_errors(title, errors):
    print(f"\n{title}")
    print("-" * 90)

    if not errors:
        print("None")
        return

    for pair_id, language, distance, text_a, text_b in errors:
        print(f"\nPair ID: {pair_id}")
        print(f"Language: {language}")
        print(f"Hamming distance: {distance}")
        print(f"Text A: {text_a}")
        print(f"Text B: {text_b}")


display_errors("FALSE POSITIVES", false_positives)
display_errors("FALSE NEGATIVES", false_negatives)

print("\nInspection completed.")
