
from processing.simhash_engine import compare_texts
from detection.entity_consistency import check_entity_consistency


def analyse_pair(text_a, text_b, entity_terms, threshold=16):
    """
    Stage 1: SimHash near-duplicate comparison.
    Stage 2: Organisation entity consistency check.

    This module does not modify the production SimHash engine.
    """

    # Stage 1: Calculate SimHash distance
    simhash_result = compare_texts(text_a, text_b)

    distance = simhash_result["hamming_distance"]
    similarity = simhash_result["similarity"]

    result = {
        "hamming_distance": distance,
        "similarity": similarity,
        "threshold": threshold,
        "near_duplicate": distance <= threshold,
        "entity_result": None,
        "final_decision": None
    }

    # Stop if messages are outside the configured threshold
    if distance > threshold:
        result["final_decision"] = "NOT_NEAR_DUPLICATE"
        return result

    # Stage 2: Check organisation entity consistency
    entity_result = check_entity_consistency(
        text_a,
        text_b,
        entity_terms
    )

    result["entity_result"] = entity_result

    if entity_result["consistent"]:
        result["final_decision"] = "RETAIN_CANDIDATE"
    else:
        result["final_decision"] = "ANALYST_REVIEW"

    return result


def run_tests():

    target_entities = [
        "Acme Bank",
        "Acme",
        "ABK"
    ]

    test_pairs = [
        {
            "name": "Different target entity",
            "a": "Customers are reporting problems accessing Acme Bank",
            "b": "Customers are reporting problems accessing the airport"
        },
        {
            "name": "Same organisation, different aliases",
            "a": "Acme Bank customers are reporting login problems",
            "b": "Acme customers are reporting login problems"
        },
        {
            "name": "Unrelated messages",
            "a": "Acme Bank customers are reporting login problems",
            "b": "The weather is sunny in Mumbai today"
        },
        {
            "name": "Contradictory wording",
            "a": "Acme Bank mobile banking services are unavailable.",
            "b": "Acme Bank mobile banking services are available."
        },
        {
            "name": "Same organisation, ABK alias",
            "a": "Acme Bank customers are reporting login problems",
            "b": "ABK customers are reporting login problems"
        }
    ]

    print("=" * 80)
    print("SOCIALWATCH - SIMHASH + ENTITY CONSISTENCY INTEGRATION")
    print("=" * 80)

    print("Configured organisation aliases:", target_entities)
    print("Testing threshold: 16")

    for item in test_pairs:

        result = analyse_pair(
            item["a"],
            item["b"],
            target_entities,
            threshold=16
        )

        print("\n" + "-" * 80)
        print("TEST:", item["name"])
        print("Post A:", item["a"])
        print("Post B:", item["b"])
        print("Hamming distance:", result["hamming_distance"])
        print("Bit similarity:", result["similarity"])
        print("Near duplicate:", result["near_duplicate"])

        if result["entity_result"] is not None:

            print(
                "Aliases in Post A:",
                result["entity_result"]["entities_in_a"]
            )

            print(
                "Aliases in Post B:",
                result["entity_result"]["entities_in_b"]
            )

            print(
                "Entity consistent:",
                result["entity_result"]["consistent"]
            )

        print("FINAL DECISION:", result["final_decision"])

    print("\n" + "=" * 80)
    print("INTEGRATION TEST COMPLETED")
    print("=" * 80)


if __name__ == "__main__":
    run_tests()
