"""Deterministic check of a draft against the arguments already on the paper.

Word overlap (Jaccard) between the draft's statement and each known claim, with words
weighted by how rare they are among that paper's known claims, so the paper's own
vocabulary counts for little. On the iteration papers it ranked drafts the independent
judge called duplicates above the rest with AUC 0.82.
"""

from __future__ import annotations

import math
import re
from collections import Counter

# Words-only thresholds.
DROP_AT = 0.12  # on 233 drafts: flagged 6 of 153 survivors, 4 judged duplicates
DEMOTE_AT = 0.08  # flagged 36 survivors, 14 judged duplicates (base rate 15%)
# Hybrid: half word overlap, half embedding cosine, each scaled by its largest value on the
# 233 tuning drafts. AUC 0.841 against 0.819 for either alone (34 duplicates: within noise).
HYBRID_DROP_AT = 0.80  # flagged 25 of 233 drafts, 13 judged duplicates
HYBRID_DEMOTE_AT = 0.65  # flagged 74, 27 judged duplicates (base rate 15%)
WORDS_MAX, COSINE_MAX = 0.156, 0.823
STOP = frozenset(
    [
        "the",
        "and",
        "that",
        "this",
        "with",
        "for",
        "are",
        "was",
        "were",
        "from",
        "their",
        "which",
        "not",
        "but",
        "has",
        "have",
        "than",
        "into",
        "more",
        "such",
        "also",
        "these",
        "those",
        "its",
        "can",
        "may",
        "does",
        "using",
        "used",
        "use",
        "paper",
        "show",
        "shows",
        "results",
        "result",
    ]
)


def words(text: str) -> set[str]:
    return {
        w
        for w in re.findall(r"[a-z0-9]+", text.lower())
        if len(w) > 2 and w not in STOP
    }


def known_similarity(statement: str, known_claims: list[str]) -> float:
    """Highest rarity-weighted Jaccard overlap with any known claim; 0 when none."""
    known = [words(c) for c in known_claims]
    count = Counter(w for k in known for w in k)
    total = len(known) + 1

    def weight(w: str) -> float:
        return math.log((total + 1) / (count[w] + 1)) + 0.1

    draft = words(statement)
    best = 0.0
    for k in known:
        if k and draft:
            union = sum(weight(w) for w in draft | k)
            best = max(best, sum(weight(w) for w in draft & k) / union)
    return best


def hybrid(words_score: float, cosine_score: float) -> float:
    return 0.5 * words_score / WORDS_MAX + 0.5 * cosine_score / COSINE_MAX
