"""Check a run directory against the artifact layout (CONTEXT section 5) and itself.

Exit status 1 if any error is found. Warnings do not fail.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .pipeline import VARIANTS

COMMON = (
    "stage",
    "variant",
    "run_id",
    "paper_id",
    "claim_id",
    "inputs",
    "status",
    "parsed_output",
)
MODEL_KEYS = (
    "prompt_digest",
    "model",
    "settings",
    "raw_response",
    "usage",
    "attempts",
    "error",
)
KEYLIKE = re.compile(
    r"sk-[A-Za-z0-9_-]{20,}|Bearer\s+[A-Za-z0-9._-]{20,}|AIza[0-9A-Za-z_-]{30,}"
)
LEGACY_ISSUES = (
    "upstream_records missing",
    "pass-through record lacks",
    "missing key claim_id",
    "join field",
    "missing runs.json",
)
RETRY = re.compile(r"-r\d+\.json$")


def read(path: Path):
    return json.loads(path.read_text())


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    legacy = False

    def error(self, where: str, message: str) -> None:
        # Runs from before layout version 2 are reported, not failed: they are frozen.
        if self.legacy and any(known in message for known in LEGACY_ISSUES):
            self.warnings.append(f"[layout v1] {where}: {message}")
        else:
            self.errors.append(f"{where}: {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def check_unit(run_dir: Path, folder: Path, report: Report, ledger: list[dict]) -> None:
    variant, paper_id = folder.name, folder.parent.name
    where = f"{paper_id[:8]}/{variant}"
    required = [
        "stage-01-claims.json",
        "stage-04-selection.json",
        "candidates.json",
        "result.json",
        "cost.json",
    ]
    for name in required:
        if not (folder / name).exists():
            report.error(where, f"missing {name}")
    if not (folder / "result.json").exists():
        return
    result = read(folder / "result.json")
    claims = result["manifest"].get("claims", [])
    for rank in range(1, len(claims) + 1):
        if not (folder / f"stage-02-evidence-claim-{rank}.json").exists():
            report.error(where, f"missing stage-02 record for claim-{rank}")
    records = sorted(p for p in folder.glob("stage-*.json"))
    for path in records:
        record = read(path)
        name = f"{where}/{path.name}"
        if RETRY.search(path.name):
            report.warn(name, "retry or resume copy")
        for key in COMMON:
            if key not in record:
                report.error(name, f"missing key {key}")
        if record.get("variant") != variant or record.get("paper_id") != paper_id:
            report.error(name, "variant or paper_id does not match its folder")
        if record.get("run_id") != run_dir.name:
            report.error(name, "run_id does not match the run folder")
        if "upstream_records" not in (
            record.get("inputs") or {}
        ) and not path.name.startswith("stage-01"):
            report.error(name, "inputs.upstream_records missing")
        if record.get("status") not in ("complete", "failed", "skipped_passthrough"):
            report.error(name, f"unknown status {record.get('status')}")
        if record.get("status") == "complete" and record.get("parsed_output") is None:
            report.error(name, "complete record without parsed_output")
        if record.get("status") == "failed" and not record.get("error"):
            report.error(name, "failed record without an error")
        if "usage" in record and record.get("status") != "skipped_passthrough":
            for key in MODEL_KEYS:
                if key not in record:
                    report.error(name, f"missing key {key}")
        elif record.get("status") == "skipped_passthrough":
            for key in ("model", "settings", "usage"):
                if key not in record:
                    report.error(name, f"pass-through record lacks {key}")
    for stray in (
        list(folder.glob("*.tmp"))
        + list(folder.glob(".*.tmp"))
        + list(folder.glob("*.part"))
    ):
        report.error(where, f"leftover temporary file {stray.name}")
    # Candidates against the result.
    candidates = (
        read(folder / "candidates.json")
        if (folder / "candidates.json").exists()
        else []
    )
    ids = [c["candidate_id"] for c in candidates]
    if len(ids) != len(set(ids)):
        report.error(where, "duplicate candidate ids")
    selected = {c["candidate_id"] for c in candidates if c["selected"]}
    if selected != {a["id"] for a in result["arguments"]}:
        report.error(where, "selected candidates differ from result.json arguments")
    if len(selected) > 2:
        report.error(where, "more than 2 arguments selected")
    for c in candidates:
        if c["selected"] and (c["drop_reason"] or c["quote_problems"]):
            report.error(
                where,
                f"{c['candidate_id']} selected but has a drop reason or quote problem",
            )
        if not c["selected"] and not c["drop_reason"]:
            report.error(where, f"{c['candidate_id']} dropped without a reason")
        if not c["candidate_id"].startswith(f"{variant}-{paper_id[:8]}-"):
            report.error(
                where, f"{c['candidate_id']} does not name its paper and variant"
            )
        for name in c["stage_records"]:
            if not (folder / name).exists():
                report.error(where, f"{c['candidate_id']} cites missing record {name}")
        for key in ("platform_argument_id", "platform_outcome", "platform_picks"):
            if key not in c:
                report.error(where, f"{c['candidate_id']} lacks the {key} join field")
    # Cost: cost.json against records and against the ledger.
    if (folder / "cost.json").exists():
        cost = read(folder / "cost.json")
        by_records = sum(read(p).get("dollars", 0.0) for p in records)
        by_cost = sum(s["dollars"] for s in cost.values())
        if abs(by_records - by_cost) > 1e-6:
            report.error(
                where,
                f"cost.json ${by_cost:.4f} differs from records ${by_records:.4f}",
            )
        by_ledger = sum(
            r["dollars"]
            for r in ledger
            if r.get("run_id") == run_dir.name
            and r.get("paper_id") == paper_id
            and r.get("variant") == variant
        )
        if by_ledger and abs(by_ledger - by_cost) > 1e-6:
            report.error(
                where, f"ledger ${by_ledger:.4f} differs from cost.json ${by_cost:.4f}"
            )


def check_run(
    run_dir: Path, ledger_path: Path = Path("logs/cost_ledger.jsonl")
) -> Report:
    report = Report()
    ledger = (
        [json.loads(x) for x in ledger_path.read_text().splitlines()]
        if ledger_path.exists()
        else []
    )
    meta = run_dir / "run.json"
    if not meta.exists():
        report.error(run_dir.name, "missing run.json")
    else:
        run = read(meta)
        report.legacy = run.get("layout_version", 1) < 2
        for key in (
            "git_commit",
            "config_hash",
            "prompt_hashes",
            "reviewer_hash",
            "model",
            "manifest_hash",
            "seeds",
            "snapshot_id",
            "variants",
        ):
            if key not in run:
                report.error("run.json", f"missing {key}")
        if run.get("git_commit", "").endswith("-dirty"):
            report.warn("run.json", "code had uncommitted changes when the run started")
    units = sorted(run_dir.glob("papers/*/*"))
    if not units:
        report.error(run_dir.name, "no units")
    for folder in units:
        if folder.name not in VARIANTS:
            report.error(str(folder), "unknown variant folder")
        elif (folder / "result.json").exists() or list(folder.glob("stage-*.json")):
            if (folder / "result.json").exists():
                check_unit(run_dir, folder, report, ledger)
            else:
                report.warn(
                    f"{folder.parent.name[:8]}/{folder.name}",
                    "unfinished unit (no result.json)",
                )
    calls = run_dir / "calls.jsonl"
    if calls.exists():
        for number, line in enumerate(calls.read_text().splitlines(), 1):
            try:
                json.loads(line)
            except ValueError:
                report.error("calls.jsonl", f"line {number} is not JSON")
    # Evaluation layout.
    evaluation = run_dir / "eval"
    if evaluation.exists():
        for name in ("runs.json", "report.md"):
            if not (evaluation / name).exists():
                report.error("eval", f"missing {name}")
        if not (evaluation / "manifest.json").exists():
            report.warn(
                "eval",
                "no manifest.json: this run was not pre-registered (fine for dev)",
            )
        if not (evaluation / "scores").is_dir():
            report.error("eval", "missing scores/")
    # Secrets scan over small text files, never printing the match.
    for path in run_dir.rglob("*"):
        if (
            path.is_file()
            and path.suffix in (".json", ".jsonl", ".md", ".csv", ".html")
            and path.stat().st_size < 50_000_000
            and KEYLIKE.search(path.read_text(errors="ignore"))
        ):
            report.error(
                str(path.relative_to(run_dir)),
                "contains something that looks like a key",
            )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir")
    args = parser.parse_args()
    report = check_run(Path(args.run_dir))
    for line in report.warnings:
        print("warning:", line)
    for line in report.errors:
        print("ERROR:", line)
    print(f"{len(report.errors)} errors, {len(report.warnings)} warnings")
    sys.exit(1 if report.errors else 0)


if __name__ == "__main__":
    main()
