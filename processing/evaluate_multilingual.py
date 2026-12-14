
"""
SocialWatch - Multilingual Semantic Evaluation

Evaluates the multilingual model against labelled
synthetic test posts and unrelated database posts.

Does not modify the database.
"""

from collections import Counter

from processing.hybrid_search import (
    fetch_investigation_posts,
    semantic_search
)

INVESTIGATION_ID = 2

QUERY = (
    "Customers are being urged to withdraw their deposits "
    "because the bank's financial position is causing concern"
)

EXPECTED_IDS = {
    "MLTEST-EN-001",
    "MLTEST-RU-001",
    "MLTEST-ZH-001",
    "MLTEST-ZHTW-001",
    "MLTEST-KO-001",
    "MLTEST-AR-001"
}


def main():

    print("SOCIALWATCH - MULTILINGUAL EVALUATION")
    print("-------------------------------------")

    posts = fetch_investigation_posts(
        INVESTIGATION_ID
    )

    scores = semantic_search(
        QUERY,
        posts
    )

    results = []

    for post, score in zip(posts, scores):

        results.append({
            "id": post["external_post_id"],
            "language": post.get("language") or "unknown",
            "score": score,
            "text": post["text"],
            "expected": (
                post["external_post_id"] in EXPECTED_IDS
            )
        })

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    print("\nLABELLED MULTILINGUAL TEST POSTS")
    print("--------------------------------")

    for item in results:

        if item["expected"]:

            print(
                f"{item['language']:6} "
                f"{item['id']:20} "
                f"Score: {item['score']:.4f}"
            )

    print("\nTOP 15 RESULTS ACROSS ALL POSTS")
    print("--------------------------------")

    for item in results[:15]:

        label = (
            "EXPECTED POSITIVE"
            if item["expected"]
            else "OTHER POST"
        )

        print(
            f"{item['score']:.4f} | "
            f"{item['language']:6} | "
            f"{label:18} | "
            f"{item['id']}"
        )

    print("\nEVALUATION SUMMARY")
    print("------------------")

    found = [
        item for item in results
        if item["expected"] and item["score"] >= 0.30
    ]

    print("Expected test posts:", len(EXPECTED_IDS))
    print("Retrieved at 0.30:", len(found))
    print("Total database posts:", len(posts))

    print("\nEvaluation completed!")


if __name__ == "__main__":
    main()
