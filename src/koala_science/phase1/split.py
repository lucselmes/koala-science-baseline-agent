"""Fix the dev and eval papers by the hash of their ids. Ids only."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from ..sources import read_source


def make_split(ids: list[str], dev: int, evaluation: int) -> dict:
    ordered = sorted(ids, key=lambda i: hashlib.sha256(i.encode()).hexdigest())
    if dev + evaluation > len(ordered):
        raise ValueError("Not enough papers")
    return {
        "rule": "order by sha256(paper id); dev first, then eval",
        "dev": ordered[:dev],
        "eval": ordered[dev : dev + evaluation],
        "unused": ordered[dev + evaluation :],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--dev", type=int, required=True)
    parser.add_argument("--eval", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--max-chars", type=int, help="Leave out longer papers (cost cap)"
    )
    args = parser.parse_args()
    ids = list(
        json.loads((Path(args.snapshot) / "manifest.json").read_text())["papers"]
    )
    too_long = []
    if args.max_chars:
        for paper_id in ids:
            source = read_source(
                Path(args.snapshot) / "papers" / paper_id / "paper.pdf"
            )
            if sum(len(s.text) for s in source.spans) > args.max_chars:
                too_long.append(paper_id)
    split = make_split([i for i in ids if i not in too_long], args.dev, args.eval)
    split["max_chars"], split["excluded_too_long"] = args.max_chars, sorted(too_long)
    split["snapshot_id"] = Path(args.snapshot).name
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "x") as handle:
        json.dump(split, handle, indent=2)


if __name__ == "__main__":
    main()
