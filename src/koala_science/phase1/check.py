"""Sanity gate for a batch: every unit done, parse rate, quotes and call counts.

Exit status 1 halts the dependent jobs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .pipeline import VARIANTS

MIN_PARSE_RATE = 0.9
MIN_QUOTE_RESOLUTION = 0.5


def check(run_dir: Path, papers: list[str]) -> list[str]:
    problems, records, parsed, quotes, bad = [], 0, 0, 0, 0
    for paper_id in papers:
        for variant in VARIANTS:
            folder = run_dir / "papers" / paper_id / variant
            unit = f"{paper_id[:8]}/{variant}"
            if not (folder / "result.json").exists():
                problems.append(f"{unit}: no result.json")
                continue
            cost = json.loads((folder / "cost.json").read_text())
            claims = len(
                json.loads((folder / "result.json").read_text())["manifest"]["claims"]
            )
            expected = {"claims": 1, "arguments": claims}
            for stage, count in expected.items():
                calls = cost.get(stage, {}).get("calls", 0)
                if not count <= calls <= 2 * count:
                    problems.append(f"{unit}: {calls} {stage} calls, expected {count}")
            if cost.get("selection_judge", {}).get("calls", 0) > 12:
                problems.append(f"{unit}: too many judge calls")
            if not claims:
                problems.append(f"{unit}: no claims")
            for path in folder.glob("stage-*.json"):
                record = json.loads(path.read_text())
                if "usage" in record:
                    records += 1
                    parsed += record["status"] == "complete"
            for item in json.loads((folder / "candidates.json").read_text()):
                quotes += len(item["candidate"]["evidence"])
                bad += len([p for p in item["quote_problems"] if "evidence_index" in p])
    parse_rate = parsed / records if records else 0
    resolution = (quotes - bad) / quotes if quotes else 0
    print(
        f"records {records}, parse rate {parse_rate:.3f}, quote resolution {resolution:.3f}"
    )
    if parse_rate < MIN_PARSE_RATE:
        problems.append(f"parse rate {parse_rate:.3f}")
    if resolution < MIN_QUOTE_RESOLUTION:
        problems.append(f"quote resolution {resolution:.3f}")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", required=True)
    parser.add_argument("--set", choices=["dev", "eval"], required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--first", type=int, help="Only the first N papers (partial batch)"
    )
    args = parser.parse_args()
    papers = json.loads(Path(args.split).read_text())[args.set][: args.first]
    problems = check(Path(args.out), papers)
    print("\n".join(problems) or "sanity check passed")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
