"""
SocialWatch - Cross-Language Semantic Search

Uses the existing multilingual embedding model.
Does not apply the entity gate used by the standard hybrid search.
"""

from processing.hybrid_search import (
    semantic_search,
    SEMANTIC_THRESHOLD,
)


def run_cross_language_search(posts, query, min_similarity=None):
    """
    Search posts across languages using semantic similarity.

    Args:
        posts: List of dictionaries containing original post text.
        query: Search phrase in any supported language.
        min_similarity: Optional similarity threshold.

    Returns:
        Matching posts ranked by semantic similarity.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if not posts:
        return []

    threshold = (
        SEMANTIC_THRESHOLD
        if min_similarity is None
        else float(min_similarity)
    )

    if not 0.0 <= threshold <= 1.0:
        raise ValueError("Similarity threshold must be between 0 and 1.")

    scores = semantic_search(query.strip(), posts)

    results = []

    for post, score in zip(posts, scores):
        if score < threshold:
            continue

        result = post.copy()
        result["search_type"] = "cross_language_semantic"
        result["matched_methods"] = ["semantic"]
        result["semantic_similarity"] = round(score, 4)
        result["topic_relevance_score"] = round(score, 4)

        results.append(result)

    results.sort(
        key=lambda item: item["semantic_similarity"],
        reverse=True
    )

    return results
