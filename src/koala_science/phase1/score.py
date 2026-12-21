"""Metrics per run and judge calibration against platform outcomes."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from statistics import mean

from ..types import PLATFORM_CHECKS
from .judge import FINAL_STATES, LABELS, load_verdicts
from .pipeline import VARIANTS
from .stub import SnapshotPlatform


def read(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def all_pass(verdict: dict | None) -> bool:
    return bool(verdict) and all(verdict[n]["passed"] for n in PLATFORM_CHECKS)


def paper_scores(run_dir: Path, paper_id: str, variant: str) -> dict:
    """Counts for one unit. A missing unit scores zero arguments."""
    folder = run_dir / "papers" / paper_id / variant
    candidates = read(folder / "candidates.json", [])
    verdicts = load_verdicts(run_dir / "eval" / "judge" / paper_id)
    cost = read(folder / "cost.json", {})
    selected = [c for c in candidates if c["selected"]]
    judged = [
        verdicts[c["candidate_id"]] for c in candidates if c["candidate_id"] in verdicts
    ]
    quotes = sum(len(c["candidate"]["evidence"]) for c in candidates)
    bad = sum(
        len([p for p in c["quote_problems"] if "evidence_index" in p])
        for c in candidates
    )
    return {
        "done": (folder / "result.json").exists(),
        "primary": sum(
            1
            for c in selected
            if not c["quote_problems"] and all_pass(verdicts.get(c["candidate_id"]))
        ),
        "candidates": len(candidates),
        "selected": len(selected),
        "quotes": quotes,
        "quotes_resolved": quotes - bad,
        "pipeline_judged": sum(1 for c in candidates if c["verdict"]),
        "pipeline_passed": sum(1 for c in candidates if all_pass(c["verdict"])),
        "independent_judged": len(judged),
        "independent_passed": sum(map(all_pass, judged)),
        **{
            f"independent_{n}": sum(v[n]["passed"] for v in judged)
            for n in PLATFORM_CHECKS
        },
        "within_paper_duplicates": sum(
            1
            for c in candidates
            if c["drop_reason"] in ("duplicate", "exact_duplicate")
        ),
        "evidence_items": quotes,
        "primary_role_candidates": sum(
            1 for c in candidates if c["claim"].get("role") == "primary"
        ),
        "role_labelled_candidates": sum(1 for c in candidates if "role" in c["claim"]),
        "calls": sum(s["calls"] for s in cost.values()),
        "dollars": sum(s["dollars"] for s in cost.values()),
        "labels": _labels(run_dir / "eval" / "labels" / paper_id, candidates),
    }


def _labels(directory: Path, candidates: list) -> dict[str, int]:
    found = load_verdicts(directory)
    counts = dict.fromkeys(LABELS, 0)
    for item in candidates:
        if item["candidate_id"] in found:
            counts[found[item["candidate_id"]]["label"]] += 1
    return counts


def summarize(rows: list[dict]) -> dict:
    total = {k: sum(r[k] for r in rows) for k in rows[0] if k != "labels"}
    judged = total["independent_judged"]
    return {
        "papers": len(rows),
        "papers_done": total["done"],
        "primary_mean": total["primary"] / len(rows),
        "candidates": total["candidates"],
        "selected": total["selected"],
        "quote_resolution": ratio(total["quotes_resolved"], total["quotes"]),
        "pipeline_pass_rate": ratio(total["pipeline_passed"], total["pipeline_judged"]),
        "independent_pass_rate": ratio(total["independent_passed"], judged),
        **{
            f"independent_{n}": ratio(total[f"independent_{n}"], judged)
            for n in PLATFORM_CHECKS
        },
        "within_paper_duplicates": total["within_paper_duplicates"],
        "evidence_per_candidate": ratio(total["evidence_items"], total["candidates"]),
        "primary_role_share": ratio(
            total["primary_role_candidates"], total["role_labelled_candidates"]
        ),
        "calls_per_paper": total["calls"] / len(rows),
        "dollars_per_paper": total["dollars"] / len(rows),
        "dollars_per_surviving_argument": ratio(total["dollars"], total["primary"]),
        "primary_per_dollar": ratio(total["primary"], total["dollars"]),
        "labels": {name: sum(r["labels"][name] for r in rows) for name in LABELS},
    }


def agreement(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs of (platform passed, judge passed)."""
    n = len(pairs)
    if not n:
        return {"n": 0}
    hit = sum(p == j for p, j in pairs) / n
    base_p = sum(p for p, _ in pairs) / n
    base_j = sum(j for _, j in pairs) / n
    chance = base_p * base_j + (1 - base_p) * (1 - base_j)
    positives = [j for p, j in pairs if p]
    negatives = [j for p, j in pairs if not p]
    return {
        "n": n,
        "agreement": hit,
        "kappa": None if chance == 1 else (hit - chance) / (1 - chance),
        "platform_pass_rate": base_p,
        "judge_pass_rate": base_j,
        "judge_pass_given_platform_pass": mean(positives) if positives else None,
        "judge_pass_given_platform_fail": mean(negatives) if negatives else None,
    }


def calibration(
    run_dir: Path, stub: SnapshotPlatform, papers: list[str] | None = None
) -> dict:
    overall, checks, clusters = [], {n: [] for n in PLATFORM_CHECKS}, []
    for paper_id in papers if papers is not None else stub.manifest["papers"]:
        start = len(overall)
        verdicts = load_verdicts(run_dir / "eval" / "calibration" / paper_id)
        for argument in stub.paper_arguments(paper_id):
            verdict = verdicts.get(argument["id"])
            if not verdict or argument.get("state") not in FINAL_STATES:
                continue
            overall.append((argument["state"] == "accepted", all_pass(verdict)))
            for check in argument.get("checks", []):
                # Checks after the first failure never ran, so they have no label.
                if check["name"] in checks and check["status"] in ("passed", "failed"):
                    checks[check["name"]].append(
                        (check["status"] == "passed", verdict[check["name"]]["passed"])
                    )
        if len(overall) > start:
            clusters.append(overall[start:])
    rng, kappas = random.Random(0), []
    for _ in range(2000 if clusters else 0):
        sample = [pair for c in rng.choices(clusters, k=len(clusters)) for pair in c]
        kappa = agreement(sample)["kappa"]
        if kappa is not None:
            kappas.append(kappa)
    kappas.sort()
    total = agreement(overall)
    if kappas:
        total["kappa_low"] = kappas[int(0.025 * len(kappas))]
        total["kappa_high"] = kappas[int(0.975 * len(kappas)) - 1]
    return {"overall": total, **{n: agreement(p) for n, p in checks.items()}}


def fmt(value) -> str:
    if value is None:
        return "-"
    return f"{value:.3f}" if isinstance(value, float) else str(value)


def table(header: list[str], rows: list[list]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + " --- |" * len(header),
        *("| " + " | ".join(map(fmt, r)) + " |" for r in rows),
        "",
    ]


def score(run_dir: Path, stub: SnapshotPlatform, papers: list[str]) -> dict:
    per = {v: [paper_scores(run_dir, p, v) for p in papers] for v in VARIANTS}
    for variant, rows in per.items():
        for paper_id, row in zip(papers, rows, strict=True):
            for metric, value in row.items():
                path = (
                    run_dir / "eval" / "scores" / variant / paper_id / f"{metric}.json"
                )
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value))
    result = {
        "papers": papers,
        "variants": {v: summarize(rows) for v, rows in per.items()},
        "calibration": calibration(run_dir, stub),
    }
    (run_dir / "eval").mkdir(parents=True, exist_ok=True)
    meta = read(run_dir / "run.json", {})
    runs = {
        variant: {
            "run_id": run_dir.name,
            "config_hash": meta.get("config_hash"),
            "git_commit": meta.get("git_commit"),
            "units": sum(r["done"] for r in rows),
        }
        for variant, rows in per.items()
    }
    (run_dir / "eval" / "runs.json").write_text(json.dumps(runs, indent=2))
    (run_dir / "eval" / "scores.json").write_text(json.dumps(result, indent=2))
    lines = [
        f"# Offline scores: {run_dir.name}",
        "",
        "All judge metrics are proxies.",
        "",
    ]
    variants = result["variants"]
    lines += table(
        ["metric", *variants],
        [
            [m, *(variants[v][m] for v in variants)]
            for m in variants["b1"]
            if m != "labels"
        ],
    )
    lines += ["## Judge calibration against platform outcomes", ""]
    keys = ["n", "agreement", "kappa", "platform_pass_rate", "judge_pass_rate"]
    lines += table(
        ["check", *keys],
        [[n, *(d.get(k) for k in keys)] for n, d in result["calibration"].items()],
    )
    lines += ["## Error labels (assigned by the coding agent, not a human)", ""]
    lines += table(
        ["label", *variants],
        [[name, *(variants[v]["labels"][name] for v in variants)] for name in LABELS],
    )
    (run_dir / "eval" / "report.md").write_text("\n".join(lines))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--split", required=True)
    parser.add_argument("--set", choices=["dev", "eval"], required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    papers = json.loads(Path(args.split).read_text())[args.set]
    score(Path(args.out), SnapshotPlatform(args.snapshot), papers)
    print((Path(args.out) / "eval" / "report.md").read_text())


if __name__ == "__main__":
    main()
