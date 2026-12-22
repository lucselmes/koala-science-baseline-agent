"""The independent judge (verifier_model): candidates, calibration and error labels.

One unit is one paper. Finished calls are reused, so reruns are free.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..audit import LoggedProvider
from ..config import load_config
from ..providers import build_provider
from ..runner import names_to_describe, paper_block
from ..sources import read_source
from ..types import Candidate, StrictModel
from .llm import LEDGER, Caller, Unavailable, prompt, system_prompt
from .pipeline import VARIANTS, as_platform
from .records import CallLog
from .schemas import JudgeVerdict
from .stub import SnapshotPlatform

JUDGE_SETTINGS = {"max_output_tokens": 12000, "thinking_level": "low"}
FINAL_STATES = ("accepted", "rejected")
LABELS = (
    "wrong_claim",
    "missing_evidence",
    "bad_evidence_use",
    "weak_argument",
    "selection_loss",
)


class ErrorLabel(StrictModel):
    label: Literal[LABELS]
    reason: str = Field(min_length=1)


class Judge:
    def __init__(self, loaded, provider, stub: SnapshotPlatform, run_dir: Path) -> None:
        self.loaded, self.provider, self.stub, self.run_dir = (
            loaded,
            provider,
            stub,
            run_dir,
        )

    def caller(self, paper_id: str, known: list[dict], directory: Path) -> Caller:
        paper = self.stub.paper(paper_id)
        source = read_source(self.stub.pdf_path(paper_id))
        names = names_to_describe(paper.get("title"), paper.get("abstract"))
        return Caller(
            self.provider,
            model=self.loaded.config.verifier_model.name,
            system=system_prompt(),
            paper_block=paper_block(source, paper, known, names),
            directory=directory,
            ledger=LEDGER,
            meta={
                "variant": "independent_judge",
                "run_id": self.run_dir.name,
                "paper_id": paper_id,
                "inputs": {"paper_content_hash": source.content_hash},
            },
            settings=JUDGE_SETTINGS,
        )

    async def judge(self, caller: Caller, name: str, argument: dict[str, str]) -> None:
        task = {
            "stage": "judge",
            "instructions": prompt(os.environ.get("JUDGE_PROMPT", "judge_independent")),
            "argument": argument,
        }
        await caller.call(name, "independent_judge", JudgeVerdict, task)

    async def candidates(self, paper_id: str) -> None:
        caller = self.caller(
            paper_id,
            self.stub.known_arguments(paper_id),
            self.run_dir / "eval" / "judge" / paper_id,
        )
        for variant in sorted(VARIANTS):
            path = self.run_dir / "papers" / paper_id / variant / "candidates.json"
            for item in json.loads(path.read_text()) if path.exists() else []:
                candidate = Candidate.model_validate(item["candidate"])
                await self.judge(
                    caller, item["candidate_id"], as_platform(candidate, paper_id)
                )

    async def calibrate(self, paper_id: str) -> None:
        arguments = self.stub.paper_arguments(paper_id)
        directory = self.run_dir / "eval" / "calibration" / paper_id
        for target in arguments:
            if target.get("state") not in FINAL_STATES:
                continue
            # What the platform's uniqueness check could have seen.
            known = [
                {"id": a["id"], "claim": a["claim"], "position": a["position"]}
                for a in sorted(arguments, key=lambda a: a["created_at"])
                if a["created_at"] < target["created_at"]
                and a.get("state") != "rejected"
            ]
            argument = {k: target[k] for k in ("claim", "position", "evidence")}
            await self.judge(
                self.caller(paper_id, known, directory), target["id"], argument
            )

    async def label(self, paper_id: str) -> None:
        """Model-assigned error labels for every candidate that did not survive."""
        caller = self.caller(
            paper_id,
            self.stub.known_arguments(paper_id),
            self.run_dir / "eval" / "labels" / paper_id,
        )
        verdicts = load_verdicts(self.run_dir / "eval" / "judge" / paper_id)
        for variant in sorted(VARIANTS):
            path = self.run_dir / "papers" / paper_id / variant / "candidates.json"
            for item in json.loads(path.read_text()) if path.exists() else []:
                independent = verdicts.get(item["candidate_id"])
                passed = independent and all(c["passed"] for c in independent.values())
                if item["selected"] and passed:
                    continue
                task = {
                    "stage": "error_label",
                    "instructions": prompt("error_label"),
                    "claim_record": item["claim"],
                    "evidence_bundle": item["bundle"],
                    "candidate": item["candidate"],
                    "quote_problems": [p["problem"] for p in item["quote_problems"]],
                    "drop_reason": item["drop_reason"],
                    "pipeline_judge": item["verdict"],
                    "independent_judge": independent,
                }
                await caller.call(item["candidate_id"], "error_label", ErrorLabel, task)


def load_verdicts(directory: Path) -> dict[str, dict]:
    """Latest complete verdict per name: name.json, then name-r2.json and so on."""
    found: dict[str, tuple[int, dict]] = {}
    for path in directory.glob("*.json"):
        record = json.loads(path.read_text())
        name, number = re.fullmatch(r"(.+?)(?:-r(\d+))?", path.stem).groups()
        revision = int(number or 1)
        if record["status"] == "complete" and revision > found.get(name, (0,))[0]:
            found[name] = (revision, record["parsed_output"])
    return {name: verdict for name, (_, verdict) in found.items()}


async def run(args: argparse.Namespace) -> int:
    split = json.loads(Path(args.split).read_text())
    paper_id = split[args.set][args.index]
    loaded = load_config(args.config)
    run_dir = Path(args.out)
    provider = LoggedProvider(
        build_provider(loaded.config.verifier_model),
        CallLog(run_dir),
        f"{paper_id}/{args.mode}",
    )
    judge = Judge(loaded, provider, SnapshotPlatform(args.snapshot), run_dir)
    try:
        await getattr(judge, args.mode)(paper_id)
    except Unavailable as exc:
        print(f"unavailable: {exc}")
        return 4
    print(f"{args.mode} done for {paper_id}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["candidates", "calibrate", "label"])
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--split", required=True)
    parser.add_argument("--set", choices=["dev", "eval", "all", "tune"], required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--config", default="agent.yaml")
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
