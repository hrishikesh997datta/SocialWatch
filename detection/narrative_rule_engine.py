
import re

# SocialWatch - Explainable Narrative Rule Engine
#
# Supplements multilingual semantic detection with transparent rules.
# Rules are indicators, not proof that a claim is true.

PATTERNS = {
    "financial_instability": [
        r"\bfinancial(?:ly)?\s+(?:trouble|unstable|broke|distress)\b",
        r"\bfinances?\s+(?:are\s+)?not\s+looking\s+good\b",
        r"\bfinancial\s+position\b",
        r"\bbalance\s+sheet\b.{0,40}\bpressure\b",
        r"\bdeposits?\s+(?:are\s+)?safe\b",
        r"\b(?:bank|banking)\s+(?:is\s+)?unstable\b",
        r"\b(?:losing money|liquidity problems|insolvency)\b",
        r"\b(?:worried|questioning)\b.{0,50}\bdeposits?\b",
        r"\b(?:broke|finished financially)\b",
    ],

    "withdrawal_panic": [
        r"\bwithdraw(?:al|ing)?\b",
        r"\bpull\s+(?:(?:your|their|my|our)\s+)?(?:money|deposits?)\b",
        r"\bget\s+(?:ur|your|their)\s+money\s+out\b",
        r"\bempty\s+(?:your|their)?\s*accounts?\b",
        r"\bmove\s+(?:your|their)?\s*(?:money|deposits?)\b.{0,40}\belsewhere\b",
        r"\btransfer\s+(?:your|their)?\s*deposits?\b.{0,40}\belsewhere\b",
        r"\btake\s+(?:your|their)?\s*money\s+out\b",
        r"\bdon't\s+leave\b.{0,40}\brupee\b",
        r"\bnot\s+a\s+warning\b.{0,100}\bjust\s+kidding\b",
    ],

    "service_disruption": [
        r"\bapp\b.{0,40}\b(?:crashing|crashes|down|failing|failed)\b",
        r"\b(?:can't|cannot|unable to)\s+(?:access|login|log in)\b",
        r"\bwebsite\b.{0,30}\b(?:down|unavailable)\b",
        r"\bpayments?\s+(?:are\s+)?failing\b",
        r"\blogin\b.{0,30}\b(?:broken|failing|errors?)\b",
        r"\bfailed\s+transfers?\b",
        r"\binaccessible\s+accounts?\b",
        r"\bsomething\s+went\s+wrong\b",
        r"\bapp\s+is\s+down\b",
        r"\bbanking\s+services?\b.{0,30}\b(?:unavailable|failing)\b",
    ],

    "customer_support": [
        r"\bcustomer\s+care\b.{0,50}\b(?:ignored|complaint|response|answers?)\b",
        r"\b(?:no|nobody|not)\b.{0,30}\banswers?\b",
        r"\bhelpline\b.{0,40}\b(?:useless|answers?|responds?)\b",
        r"\b(?:anyone|somebody)\s+got\s+a\s+response\b",
        r"\bstill\s+waiting\b",
        r"\bneed\s+help\b",
        r"\bpls\s+help\b",
        r"\bhelp\s+resolving\b",
        r"\bhasn't\s+replied\b",
        r"\bnot\s+responding\b",
        r"\b(?:unanswered|unresolved)\s+(?:query|complaint|ticket)\b",
        r"\b(?:support|customer service)\b.{0,50}\b(?:complaint|help|response|ticket)\b",
        r"\bcomplaint\b.{0,50}\b(?:ignored|unanswered|unresolved)\b",
    ],
}

SUPPRESSORS = {
    "service_disruption": [
        r"\bworks?\s+fine\b",
        r"\bno\s+(?:login|access|technical)\s+issues?\b",
        r"\bno\s+problems?\b",
    ],

    "customer_support": [
        r"\bexcellent\s+customer\s+support\b",
        r"\bissue\s+was\s+resolved\b",
        r"\bresolved\s+(?:quickly|successfully)\b",
    ],
}

# Existing semantic competition setting.
COMPETITION_MARGIN = 0.03

# Experimental analyst-review settings.
# These are similarity scores, not calibrated probabilities.
REVIEW_SCORE_FLOOR = 0.30
REVIEW_SCORE_CEILING = 0.50

def compile_patterns(patterns):
    return [re.compile(p, re.IGNORECASE) for p in patterns]

COMPILED_PATTERNS = {
    category: compile_patterns(patterns)
    for category, patterns in PATTERNS.items()
}

COMPILED_SUPPRESSORS = {
    category: compile_patterns(patterns)
    for category, patterns in SUPPRESSORS.items()
}

def detect_rule_evidence(text):
    """
    Return explicit rule matches and evidence for each category.
    """
    text = text or ""
    results = {}

    for category, patterns in COMPILED_PATTERNS.items():
        evidence = []

        for pattern in patterns:
            match = pattern.search(text)

            if match:
                evidence.append(match.group(0))

        evidence = list(dict.fromkeys(evidence))

        suppressors = COMPILED_SUPPRESSORS.get(category, [])

        suppressed = any(
            pattern.search(text)
            for pattern in suppressors
        )

        results[category] = {
            "matched": bool(evidence) and not suppressed,
            "evidence": evidence,
            "suppressed": suppressed,
        }

    return results

def classify_with_evidence(text, semantic_scores, threshold=0.50):
    """
    Combine semantic scores with explicit rule evidence.

    Classification stages:
    1. Semantic threshold matching.
    2. Explicit rule matching.
    3. Semantic category competition.
    4. Analyst-review assessment.

    Low-scoring relevant-looking posts can be flagged for review
    without automatically assigning a narrative category.
    """
    rule_results = detect_rule_evidence(text)

    predicted = set()
    evidence = {}
    suppressed_categories = {}

    # Stage 1: Initial semantic and rule-based predictions.
    for category in PATTERNS:
        semantic_score = semantic_scores.get(category, 0.0)
        rule_result = rule_results[category]

        semantic_match = semantic_score >= threshold
        rule_match = rule_result["matched"]

        if semantic_match or rule_match:
            predicted.add(category)

            evidence[category] = {
                "semantic_score": round(semantic_score, 4),
                "semantic_match": semantic_match,
                "rule_match": rule_match,
                "rule_evidence": rule_result["evidence"],
            }

    # Stage 2: Resolve weaker semantic-only category overlaps.
    initial_predictions = set(predicted)

    for category in initial_predictions:

        # Never suppress an explicitly rule-supported category.
        if rule_results[category]["matched"]:
            continue

        category_score = semantic_scores.get(category, 0.0)

        stronger_categories = [
            other
            for other in initial_predictions
            if other != category
            and (
                semantic_scores.get(other, 0.0) - category_score
                > COMPETITION_MARGIN
            )
        ]

        if stronger_categories:
            stronger_categories.sort(
                key=lambda item: semantic_scores.get(item, 0.0),
                reverse=True
            )

            predicted.discard(category)

            suppressed_categories[category] = {
                "reason": "Weaker semantic score than another detected category",
                "suppressed_by": stronger_categories,
                "semantic_score": round(category_score, 4),
            }

    # Stage 3: Semantic ambiguity assessment.
    ranked = sorted(
        semantic_scores.items(),
        key=lambda item: item[1],
        reverse=True
    )

    margin = (
        ranked[0][1] - ranked[1][1]
        if len(ranked) >= 2 else 1.0
    )

    # Existing close-score review condition.
    ambiguity_review = (
        bool(predicted)
        and margin < COMPETITION_MARGIN
    )

    # Stage 4: Absolute low-score review condition.
    top_category = ranked[0][0] if ranked else None
    top_score = float(ranked[0][1]) if ranked else 0.0

    low_score_review = (
        not predicted
        and REVIEW_SCORE_FLOOR <= top_score < REVIEW_SCORE_CEILING
    )

    needs_review = ambiguity_review or low_score_review

    review_reasons = []

    if ambiguity_review:
        review_reasons.append("Competing narrative scores are very close")

    if low_score_review:
        review_reasons.append(
            "Top semantic score is below classification threshold "
            "but within the analyst-review range"
        )

    return {
        "predicted": sorted(predicted),
        "evidence": {
            category: evidence[category]
            for category in predicted
        },
        "suppressed_categories": suppressed_categories,
        "needs_review": needs_review,
        "review_reasons": review_reasons,
        "review_candidate": top_category if low_score_review else None,
        "review_candidate_score": round(top_score, 4),
        "semantic_margin": round(margin, 4),
    }