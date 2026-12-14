
from processing.simhash_engine import compare_texts

TEST_CASES = [
    {
        "category": "Minor wording change",
        "text_a": "Acme Bank mobile banking services are reportedly unavailable.",
        "text_b": "Acme Bank's mobile banking services are reportedly unavailable."
    },
    {
        "category": "Added words",
        "text_a": "Customers should withdraw deposits from Acme Bank immediately.",
        "text_b": "Customers should immediately withdraw their deposits from Acme Bank."
    },
    {
        "category": "Punctuation change",
        "text_a": "Acme Bank is running out of money!",
        "text_b": "Acme Bank is running out of money."
    },
    {
        "category": "Word replacement",
        "text_a": "Acme Bank customers are reporting login problems.",
        "text_b": "Acme Bank customers are reporting access problems."
    },
    {
        "category": "Hashtag addition",
        "text_a": "Acme Bank customers are facing service disruption.",
        "text_b": "Acme Bank customers are facing service disruption. #AcmeBank"
    },
    {
        "category": "Unrelated messages",
        "text_a": "Acme Bank customers are reporting login problems.",
        "text_b": "The weather is sunny in Mumbai today."
    },
    {
        "category": "Contradictory wording",
        "text_a": "Acme Bank mobile banking services are unavailable.",
        "text_b": "Acme Bank mobile banking services are available."
    }
]

print("=" * 75)
print("SOCIALWATCH - CONTROLLED SIMHASH VARIANT TEST")
print("=" * 75)

for case in TEST_CASES:
    result = compare_texts(case["text_a"], case["text_b"])

    print(f"\nCategory: {case['category']}")
    print(f"Text A: {case['text_a']}")
    print(f"Text B: {case['text_b']}")
    print(f"Hamming distance: {result['hamming_distance']}")
    print(f"Bit similarity: {result['similarity']}")

print("\n" + "=" * 75)
print("TEST COMPLETED")
print("=" * 75)
