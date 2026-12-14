"""
SocialWatch - Multilingual Semantic Smoke Test

Purpose:
- Test English-to-multilingual semantic retrieval.
- Compare one relevant and one unrelated post per language.
- Report scores and whether the configured semantic threshold is met.

This is a smoke test, not a multilingual accuracy benchmark.
Run from the SocialWatch project root:
    python tests/test_multilingual_semantic.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from processing.hybrid_search import (
    SEMANTIC_THRESHOLD,
    semantic_search,
)


QUERY = "financial difficulties"

TEST_CASES = [
    {
        "language": "English",
        "relevant": "Acme Bank is facing serious financial difficulties.",
        "unrelated": "Acme Bank launched a new mobile application today.",
    },
    {
        "language": "Hindi",
        "relevant": "Acme Bank गंभीर वित्तीय कठिनाइयों का सामना कर रहा है।",
        "unrelated": "Acme Bank ने आज एक नया मोबाइल एप्लिकेशन लॉन्च किया।",
    },
    {
        "language": "Chinese (Simplified)",
        "relevant": "Acme Bank 正面临严重的财务困难。",
        "unrelated": "Acme Bank 今天推出了一款新的手机应用程序。",
    },
    {
        "language": "Russian",
        "relevant": "Acme Bank сталкивается с серьезными финансовыми трудностями.",
        "unrelated": "Acme Bank сегодня запустил новое мобильное приложение.",
    },
    {
        "language": "Arabic",
        "relevant": "يواجه Acme Bank صعوبات مالية خطيرة.",
        "unrelated": "أطلق Acme Bank اليوم تطبيقًا جديدًا للهاتف المحمول.",
    },
    {
        "language": "Korean",
        "relevant": "Acme Bank는 심각한 재정적 어려움에 직면해 있습니다.",
        "unrelated": "Acme Bank는 오늘 새로운 모바일 애플리케이션을 출시했습니다.",
    },
]

def main():
    posts = []
    metadata = []

    for case in TEST_CASES:
        posts.append({"text": case["relevant"]})
        metadata.append((case["language"], "relevant"))

        posts.append({"text": case["unrelated"]})
        metadata.append((case["language"], "unrelated"))

    print("\nSOCIALWATCH - MULTILINGUAL SEMANTIC SMOKE TEST")
    print("=" * 58)
    print("Query:", QUERY)
    print("Languages:", len(TEST_CASES))
    print("Semantic threshold:", SEMANTIC_THRESHOLD)
    print("Test type: English query against multilingual posts")

    scores = semantic_search(QUERY, posts)

    print("\nRESULTS")
    print("-" * 58)

    relevant_above_threshold = 0
    unrelated_below_threshold = 0
    relevant_ranked_higher = 0

    for index, case in enumerate(TEST_CASES):
        relevant_score = scores[index * 2]
        unrelated_score = scores[index * 2 + 1]

        relevant_pass = relevant_score >= SEMANTIC_THRESHOLD
        unrelated_rejected = unrelated_score < SEMANTIC_THRESHOLD
        relevant_higher = relevant_score > unrelated_score

        relevant_above_threshold += int(relevant_pass)
        unrelated_below_threshold += int(unrelated_rejected)
        relevant_ranked_higher += int(relevant_higher)

        print(f"\n{case['language']}")
        print(f"  Relevant score:   {relevant_score:.4f} "
              f"({'PASS' if relevant_pass else 'BELOW THRESHOLD'})")
        print(f"  Unrelated score:  {unrelated_score:.4f} "
              f"({'BELOW THRESHOLD' if unrelated_rejected else 'ABOVE THRESHOLD'})")
        print(f"  Relevant ranked higher: {'YES' if relevant_higher else 'NO'}")

    print("\nSUMMARY")
    print("-" * 58)
    print(f"Relevant posts above threshold: "
          f"{relevant_above_threshold}/{len(TEST_CASES)}")
    print(f"Unrelated posts below threshold: "
          f"{unrelated_below_threshold}/{len(TEST_CASES)}")
    print(f"Relevant score higher than unrelated: "
          f"{relevant_ranked_higher}/{len(TEST_CASES)}")

    print("\nINTERPRETATION")
    print("- This is a small functional smoke test, not an accuracy benchmark.")
    print("- Scores are model cosine similarities, not probabilities.")
    print("- Review each language separately; do not tune the threshold from")
    print("  this small sample alone.")
    print("- If a relevant post is below threshold but scores higher than its")
    print("  unrelated control, the model shows relative semantic separation,")
    print("  but the current threshold may be restrictive for that example.")

if __name__ == "__main__":
    main()
