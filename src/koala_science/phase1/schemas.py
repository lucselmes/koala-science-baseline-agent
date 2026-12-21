"""Stage output contracts. Claims reuse the stock ClaimMap."""

from __future__ import annotations

from pydantic import Field

from ..types import Candidate, Check, ClaimMap, StrictModel

SCHEMA_VERSION = 2
MAX_CLAIMS = 5
MAX_BUNDLE = 8
MAX_CANDIDATES = 2


class ArgumentProposals(StrictModel):
    """Stage 3 output (schema v2): up to 2 candidates plus why, so empty drafts are explained."""

    candidates: list[Candidate]
    decision_note: str = Field(min_length=1)


class JudgeVerdict(StrictModel):
    moderation: Check
    validity: Check
    relevance: Check
    uniqueness: Check
    verification: Check


class DuplicatePair(StrictModel):
    keep_id: str
    drop_id: str


class Duplicates(StrictModel):
    pairs: list[DuplicatePair]


def check_claims(result: ClaimMap, spans: set[str]) -> None:
    # Limits live here, not in the schema: Gemini rejects large array bounds.
    if len(result.claims) > MAX_CLAIMS:
        raise ValueError(f"More than {MAX_CLAIMS} claims")
    for claim in result.claims:
        if len(claim.span_ids) > MAX_BUNDLE:
            raise ValueError(f"More than {MAX_BUNDLE} spans for one claim")
        if (
            len(set(claim.span_ids)) != len(claim.span_ids)
            or not set(claim.span_ids) <= spans
        ):
            raise ValueError("Claim cites unknown or repeated spans")
