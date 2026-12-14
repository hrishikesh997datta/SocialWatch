
import re
import unicodedata


def normalize_text(text):
    text = unicodedata.normalize("NFC", text)
    return text.casefold()


def find_entity_matches(text, entity_terms):
    normalized_text = normalize_text(text)
    matched_terms = []

    for term in entity_terms:
        term = term.strip()

        if not term:
            continue

        normalized_term = normalize_text(term)

        escaped_term = re.escape(normalized_term)
        escaped_term = escaped_term.replace(r"\ ", r"\s+")

        pattern = rf"(?<!\w){escaped_term}(?!\w)"

        if re.search(pattern, normalized_text):
            matched_terms.append(term)

    return matched_terms


def check_entity_consistency(text_a, text_b, entity_terms):
    """
    All entity_terms are configured names or aliases of
    the same target organisation.

    Both posts must mention at least one configured alias.
    The aliases do not need to be identical.
    """

    matches_a = find_entity_matches(text_a, entity_terms)
    matches_b = find_entity_matches(text_b, entity_terms)

    consistent = bool(matches_a) and bool(matches_b)

    return {
        "consistent": consistent,
        "entities_in_a": matches_a,
        "entities_in_b": matches_b,
        "decision": (
            "RETAIN_CANDIDATE"
            if consistent
            else "REVIEW_OR_REJECT"
        )
    }


if __name__ == "__main__":

    target_entities = [
        "Acme Bank",
        "Acme",
        "ABK"
    ]

    test_pairs = [
        (
            "Customers are reporting problems accessing Acme Bank",
            "Customers are reporting problems accessing the airport"
        ),
        (
            "Acme Bank customers are reporting login problems",
            "Acme customers are reporting access problems"
        ),
        (
            "Acme Bank mobile banking is unavailable",
            "The weather is sunny in Mumbai"
        ),
        (
            "Acme Bank customers are reporting login problems",
            "ABK customers are reporting access problems"
        )
    ]

    print("=" * 70)
    print("SOCIALWATCH - ENTITY CONSISTENCY CHECK")
    print("=" * 70)

    print("Configured organisation aliases:", target_entities)

    for index, (text_a, text_b) in enumerate(test_pairs, start=1):

        result = check_entity_consistency(
            text_a,
            text_b,
            target_entities
        )

        print(f"\nTest case {index}")
        print("Post A:", text_a)
        print("Post B:", text_b)
        print("Aliases in A:", result["entities_in_a"])
        print("Aliases in B:", result["entities_in_b"])
        print("Decision:", result["decision"])

    print("\nENTITY CONSISTENCY TEST COMPLETED")
