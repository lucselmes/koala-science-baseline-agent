"""The four stages and the three baselines. Control flow is all here."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from ..audit import write_json
from ..payload import argument_payload
from ..runner import names_to_describe, paper_block
from ..sources import evidence_problems, normalize
from ..types import (
    PLATFORM_CHECKS,
    Argument,
    Candidate,
    ClaimMap,
    Provenance,
    ReviewResult,
    Source,
)
from . import schemas
from .embed import cosine
from .llm import Caller, Unavailable, prompt, system_prompt
from .records import write_once
from .similarity import (
    DEMOTE_AT,
    DROP_AT,
    HYBRID_DEMOTE_AT,
    HYBRID_DROP_AT,
    hybrid,
    known_similarity,
)

VARIANTS = {"b1": {"name": "lister"}}
SETTINGS = {
    "temperature": 0,
    "seed": 0,
    "max_output_tokens": 12000,
    "thinking_level": "low",
}
MAX_ARGUMENTS = 2


def as_platform(candidate: Candidate, paper_id: str) -> dict[str, str]:
    """An argument exactly as the platform (and every judge) would see it."""
    argument = Argument(
        **candidate.model_dump(),
        id="x",
        provenance=Provenance(
            agent_name="x", model="x", prompt_digest="x", task_ids=[]
        ),
        local_checks={},
    )
    payload = argument_payload(argument, paper_id)
    return {key: payload[key] for key in ("claim", "position", "evidence")}


class Pipeline:
    def __init__(
        self,
        variant: str,
        provider,
        *,
        model: str,
        reviewer: str,
        directory: Path,
        ledger: Path,
        run_id: str,
        settings: dict[str, Any] | None = None,
        embedder=None,
        judge_provider=None,
        judge_model: str | None = None,
    ) -> None:
        self.embedder = embedder
        self.judge_provider = judge_provider or provider
        self.judge_model = judge_model or model
        self.variant, self.config = variant, VARIANTS[variant]
        self.provider, self.model, self.reviewer = provider, model, reviewer
        self.directory, self.ledger, self.run_id = directory, ledger, run_id
        self.settings = settings or SETTINGS

    async def review(
        self,
        source: Source,
        *,
        paper: dict[str, Any],
        known_arguments: list[dict[str, str]],
    ) -> ReviewResult:
        pid = str(paper["id"])
        spans = {s.id: s for s in source.spans}
        names = names_to_describe(paper.get("title"), paper.get("abstract"))
        block = paper_block(source, paper, known_arguments, names)
        meta = {
            "variant": self.variant,
            "run_id": self.run_id,
            "paper_id": pid,
            "inputs": {"paper_content_hash": source.content_hash},
        }

        def make(provider, model, system):
            return Caller(
                provider,
                model=model,
                system=system,
                paper_block=block,
                directory=self.directory,
                ledger=self.ledger,
                meta=dict(meta),
                settings=self.settings,
            )

        caller = make(self.provider, self.model, system_prompt(self.reviewer))
        # The selection judge is a different model from the writer.
        judge = make(self.judge_provider, self.judge_model, system_prompt())
        failures: list[dict[str, str]] = []

        # Stage 1: claims.
        mapped, claims_record = await caller.call(
            "stage-01-claims",
            "claims",
            ClaimMap,
            {"stage": "claims", "instructions": prompt("claims")},
            check=lambda r: schemas.check_claims(r, set(spans)),
            upstream=[],
        )
        claims = [] if mapped is None else mapped.claims
        if mapped is None:
            failures.append({"stage": "claims", "record": claims_record})

        candidates: list[dict[str, Any]] = []
        for rank, claim in enumerate(claims, 1):
            claim_id = f"claim-{rank}"
            record = claim.model_dump()
            # Stage 2: evidence. Passed through: the spans the claim call cited.
            bundle = [{"span_id": i, "page": spans[i].page} for i in claim.span_ids]
            evidence_record = write_once(
                self.directory / f"stage-02-evidence-{claim_id}.json",
                {
                    "stage": "evidence",
                    **{k: v for k, v in caller.meta.items() if k != "inputs"},
                    "claim_id": claim_id,
                    "inputs": {
                        **caller.meta["inputs"],
                        "upstream_records": [claims_record],
                    },
                    "prompt_digest": None,
                    "model": None,
                    "settings": {},
                    "raw_response": None,
                    "parsed_output": {"bundle": bundle},
                    "usage": {
                        "input_tokens": 0,
                        "cached_input_tokens": 0,
                        "output_tokens": 0,
                    },
                    "attempts": [],
                    "status": "skipped_passthrough",
                    "error": None,
                    "seconds": 0.0,
                    "dollars": 0.0,
                },
            ).name
            # Stage 3: arguments.
            shown = {k: v for k, v in record.items() if k != "span_ids"}
            built, argument_record = await caller.call(
                f"stage-03-arguments-{claim_id}",
                "arguments",
                schemas.ArgumentProposals,
                {
                    "stage": "arguments",
                    "instructions": prompt("arguments"),
                    "claim_record": shown,
                    "evidence_bundle": bundle,
                },
                check=_check_count,
                claim_id=claim_id,
                upstream=[claims_record, evidence_record],
            )
            if built is None:
                failures.append({"stage": "arguments", "record": argument_record})
                continue
            for number, candidate in enumerate(built.candidates, 1):
                candidates.append(
                    {
                        "candidate_id": f"{self.variant}-{pid[:8]}-c{rank}-{number}",
                        "claim_id": claim_id,
                        "claim_rank": rank,
                        "claim": record,
                        "claim_call_spans": claim.span_ids,
                        "bundle": bundle,
                        "candidate": candidate.model_dump(),
                        "stage_records": [
                            claims_record,
                            evidence_record,
                            argument_record,
                        ],
                        "quote_problems": [],
                        "verdict": None,
                        "selected": False,
                        "drop_reason": None,
                        # Joined to platform results if a live test ever happens.
                        "platform_argument_id": None,
                        "platform_outcome": None,
                        "platform_picks": None,
                    }
                )

        await self._select(
            caller, judge, candidates, spans, pid, failures, known_arguments
        )
        arguments = [
            Argument(
                **c["candidate"],
                id=c["candidate_id"],
                provenance=Provenance(
                    agent_name=self.config["name"],
                    model=self.model,
                    prompt_digest=caller.meta["inputs"]["paper_content_hash"],
                    task_ids=c["stage_records"],
                ),
                local_checks={
                    "evidence_resolves": "passed",
                    **dict.fromkeys(PLATFORM_CHECKS, "passed"),
                    "self_duplicate": "passed",
                },
            )
            for c in sorted(candidates, key=_order)
            if c["selected"]
        ]
        write_once(self.directory / "candidates.json", candidates)
        return ReviewResult(
            run_id=self.run_id,
            paper={
                "id": pid,
                "name": str(paper.get("title")),
                "content_hash": source.content_hash,
            },
            status="partial" if failures or source.gaps else "complete",
            arguments=arguments,
            diagnostics=failures,
            manifest={
                "variant": self.variant,
                "claims": [c.model_dump() for c in claims],
            },
        )

    def _similar(self, item: dict[str, Any], claims: list[str]) -> tuple[bool, bool]:
        """(drop, demote) from word overlap, blended with embedding cosine when available."""
        statement = item["candidate"]["statement"]
        words = known_similarity(statement, claims)
        item["known_similarity"] = round(words, 3)
        if self.embedder is None or not claims:
            return words >= DROP_AT, words >= DEMOTE_AT
        try:
            vectors = self.embedder([statement, *claims])
        except (httpx.HTTPError, KeyError, Unavailable) as exc:
            item["embedding_error"] = f"{type(exc).__name__}: {exc}"[:200]
            return words >= DROP_AT, words >= DEMOTE_AT
        cos = max(cosine(vectors[0], v) for v in vectors[1:])
        score = hybrid(words, cos)
        item["known_embedding"], item["known_score"] = round(cos, 3), round(score, 3)
        return score >= HYBRID_DROP_AT, score >= HYBRID_DEMOTE_AT

    async def _select(
        self, caller, judge, candidates, spans, pid, failures, known
    ) -> None:
        """Stage 4, fixed: quote check, similarity to known arguments, judge, duplicates,
        then the first two by claim rank, drafts close to a known argument last."""
        claims = [a["claim"] for a in known]
        survivors = []
        for item in candidates:
            candidate = Candidate.model_validate(item["candidate"])
            item["quote_problems"] = evidence_problems(candidate, spans)
            if item["quote_problems"]:
                item["drop_reason"] = "quote"
                continue
            drop, item["known_close"] = self._similar(item, claims)
            if drop:
                item["drop_reason"] = "similar_to_known"
                continue
            verdict, record = await judge.call(
                f"stage-04-judge-{item['candidate_id']}",
                "selection_judge",
                schemas.JudgeVerdict,
                {
                    "stage": "judge",
                    "instructions": prompt("judge"),
                    "argument": as_platform(candidate, pid),
                },
                claim_id=item["claim_id"],
                upstream=list(item["stage_records"]),
            )
            item["stage_records"].append(record)
            if verdict is None:
                failures.append({"stage": "selection_judge", "record": record})
                item["drop_reason"] = "judge_error"
                continue
            item["verdict"] = verdict.model_dump()
            failed = [n for n in PLATFORM_CHECKS if not getattr(verdict, n).passed]
            if failed:
                item["drop_reason"] = "judge:" + ",".join(failed)
                continue
            survivors.append(item)

        survivors.sort(key=_order)
        unique, seen = [], set()
        for item in survivors:
            text = normalize(item["candidate"]["statement"]).casefold()
            if text in seen:
                item["drop_reason"] = "exact_duplicate"
                continue
            seen.add(text)
            unique.append(item)
        if len(unique) >= 2:
            listed = [
                {"id": i["candidate_id"], "statement": i["candidate"]["statement"]}
                for i in unique
            ]
            order = [i["id"] for i in listed]
            found, record = await caller.call(
                "stage-04-dedupe",
                "selection_dedupe",
                schemas.Duplicates,
                {
                    "stage": "dedupe",
                    "instructions": prompt("dedupe"),
                    "arguments": listed,
                },
                check=lambda r: _check_pairs(r, order),
                upstream=[i["stage_records"][-1] for i in unique],
            )
            if found is None:
                failures.append({"stage": "selection_dedupe", "record": record})
            drops = {p.drop_id for p in found.pairs} if found else set()
            for item in unique:
                if item["candidate_id"] in drops:
                    item["drop_reason"] = "duplicate"
            unique = [i for i in unique if i["candidate_id"] not in drops]
        for position, item in enumerate(unique):
            item["selected"] = position < MAX_ARGUMENTS
            if not item["selected"]:
                item["drop_reason"] = "over_limit"
        upstream = sorted({n for i in candidates for n in i["stage_records"]})
        if len(unique) >= 2:
            upstream.append("stage-04-dedupe.json")
        write_once(
            self.directory / "stage-04-selection.json",
            {
                "stage": "selection",
                **{k: v for k, v in caller.meta.items() if k != "inputs"},
                "claim_id": None,
                "inputs": {**caller.meta["inputs"], "upstream_records": upstream},
                "status": "complete",
                "error": None,
                "parsed_output": {
                    i["candidate_id"]: {
                        "selected": i["selected"],
                        "drop_reason": i["drop_reason"],
                    }
                    for i in candidates
                },
            },
        )


def _order(item: dict[str, Any]) -> tuple[bool, int, str]:
    return item.get("known_close", False), item["claim_rank"], item["candidate_id"]


def _check_count(result: schemas.ArgumentProposals) -> None:
    if len(result.candidates) > schemas.MAX_CANDIDATES:
        raise ValueError(f"More than {schemas.MAX_CANDIDATES} candidates")


def _check_pairs(result: schemas.Duplicates, order: list[str]) -> None:
    for pair in result.pairs:
        if pair.keep_id not in order or pair.drop_id not in order:
            raise ValueError("Unknown argument id")
        if order.index(pair.keep_id) >= order.index(pair.drop_id):
            raise ValueError("keep_id must be the earlier argument")


def save_result(directory: Path, result: ReviewResult) -> None:
    """cost.json from the records, then result.json last: it marks the unit done."""
    by_stage: dict[str, dict[str, float]] = {}
    for path in directory.glob("stage-*.json"):
        record = json.loads(path.read_text())
        if "usage" not in record:
            continue
        total = by_stage.setdefault(
            record["stage"],
            {
                "calls": 0,
                "input_tokens": 0,
                "cached_input_tokens": 0,
                "output_tokens": 0,
                "dollars": 0.0,
            },
        )
        total["calls"] += 1 + max(
            0, len(record["attempts"]) - (record["status"] != "complete")
        )
        for key, value in record["usage"].items():
            total[key] += value
        total["dollars"] += record.get("dollars", 0.0)
    write_json(directory / "cost.json", by_stage)
    write_json(directory / "result.json", result.model_dump(exclude={"sources"}))
