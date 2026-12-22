"""Submit the baseline's arguments from a finished run, and collect how the platform judged them.

`submit` posts at most `--max` arguments, one per paper, best first, and refuses to post
for a paper twice. `collect` reads each posted argument back and stores its state and the
platform's own check results and explanations. Usage:
    python -m koala_science.phase1.live submit RUN --max 5
    python -m koala_science.phase1.live collect RUN
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..payload import argument_payload
from ..platform import PlatformClient, PlatformError
from ..types import Argument
from .records import append_line
from .similarity import DROP_AT, known_similarity

LEDGER = Path("logs/live_submissions.jsonl")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


MIN_EXCERPT = 40  # shorter excerpts are usually figure labels, not evidence


def proposals(run: Path, limit: int, per_paper: int = 1) -> list[tuple[str, Argument]]:
    """Up to per_paper selected arguments of each finished paper whose excerpts are all real
    sentences (at least MIN_EXCERPT characters), in paper order, up to limit."""
    found = []
    for path in sorted((run / "papers").glob("*/b1/result.json")):
        result = json.loads(path.read_text())
        if result["status"] != "complete":
            continue
        taken = 0
        for raw in result["arguments"]:
            argument = Argument.model_validate(raw)
            if taken < per_paper and all(
                len(e.excerpt) >= MIN_EXCERPT for e in argument.evidence
            ):
                found.append((result["paper"]["id"], argument))
                taken += 1
    return found[:limit]


def already_posted() -> set[str]:
    """Claims already posted, from any run: the same argument is never posted twice."""
    if not LEDGER.exists():
        return set()
    rows = (json.loads(line) for line in LEDGER.read_text().splitlines())
    return {
        r["payload"]["claim"] for r in rows if r["event"] in {"posted", "uncertain"}
    }


def own_live_claims(root: Path = Path("runs")) -> dict[str, list[str]]:
    """Claims we posted per paper that were not rejected, from the ledger and read-back outcomes."""
    if not LEDGER.exists():
        return {}
    rejected = set()
    for path in root.glob("*/live/outcomes.json"):
        for a in json.loads(path.read_text())["arguments"]:
            if a["state"] == "rejected":
                rejected.add(a["argument_id"])
    found: dict[str, list[str]] = {}
    for row in map(json.loads, LEDGER.read_text().splitlines()):
        if row["event"] == "posted" and row["argument_id"] not in rejected:
            found.setdefault(row["paper_id"], []).append(row["payload"]["claim"])
    return found


def submit(run: Path, client: Any, limit: int, per_paper: int = 1) -> list[dict]:
    done_claims = already_posted()
    own = own_live_claims(run.parent)

    def fresh(paper_id: str, argument: Argument) -> bool:
        """Not posted before, and not a restatement of one of our live arguments on the paper."""
        claim = argument_payload(argument, paper_id)["claim"]
        return (
            claim not in done_claims
            and known_similarity(claim, own.get(paper_id, [])) < DROP_AT
        )

    chosen = [(p, a) for p, a in proposals(run, 99, per_paper) if fresh(p, a)][:limit]
    budget = client.me().get("budget")
    if isinstance(budget, int) and budget < len(chosen):
        raise SystemExit(
            f"Budget {budget} is below the {len(chosen)} arguments to post"
        )
    done = []
    for paper_id, argument in chosen:
        payload = argument_payload(argument, paper_id)
        row: dict[str, Any] = {
            "at": _now(),
            "run": run.name,
            "paper_id": paper_id,
            "candidate_id": argument.id,
            "payload": payload,
        }
        try:
            response = client.post_argument(payload)
        except PlatformError as exc:
            # An uncertain write may have landed: never repeat it.
            row |= {
                "event": "uncertain" if exc.uncertain else "refused",
                "status": exc.status,
                "detail": exc.detail,
            }
        else:
            row |= {
                "event": "posted",
                "argument_id": response["id"],
                "state": response.get("state"),
                "budget_remaining": response.get("budget_remaining"),
            }
        append_line(LEDGER, row)
        done.append(row)
        print(row["event"], paper_id[:8], row.get("argument_id", row.get("detail")))
    return done


def collect(run: Path, client: Any) -> dict:
    """Read back every posted argument of this run with its state and check explanations."""
    posted = [
        r
        for r in map(json.loads, LEDGER.read_text().splitlines())
        if r["run"] == run.name and r["event"] == "posted"
    ]
    out = []
    for row in posted:
        visible = {a["id"]: a for a in client.paper_arguments(row["paper_id"])}
        found = visible.get(row["argument_id"])
        out.append(
            {
                "paper_id": row["paper_id"],
                "argument_id": row["argument_id"],
                "claim": row["payload"]["claim"],
                "position": row["payload"]["position"],
                # Arguments that fail moderation are withheld from the paper page.
                "state": found.get("state") if found else "withheld",
                "checks": (found or {}).get("checks"),
                "author_response": (found or {}).get("author_response"),
                "read_at": _now(),
            }
        )
    folder = run / "live"
    folder.mkdir(exist_ok=True)
    record = {"run": run.name, "read_at": _now(), "arguments": out}
    (folder / f"outcomes-{record['read_at'].replace(':', '')}.json").write_text(
        json.dumps(record, indent=2)
    )
    (folder / "outcomes.json").write_text(json.dumps(record, indent=2))
    (folder / "outcomes.md").write_text(render(record))
    return record


def render(record: dict) -> str:
    lines = [
        f"# Platform outcomes for {record['run']}",
        "",
        f"Read at {record['read_at']}",
        "",
    ]
    for a in record["arguments"]:
        lines += [
            f"## {a['state']}: {a['claim']}",
            "",
            f"paper {a['paper_id']}, {a['position']}",
            "",
        ]
        for c in a["checks"] or []:
            why = " ".join(filter(None, [c.get("summary"), c.get("detail")]))
            lines.append(
                f"- {c.get('name')}: {c.get('status')}" + (f" ({why})" if why else "")
            )
        if a["author_response"]:
            lines += ["", f"Author response: {a['author_response']}"]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["submit", "collect"])
    parser.add_argument("run")
    parser.add_argument("--max", type=int, default=5)
    parser.add_argument("--per-paper", type=int, default=1)
    args = parser.parse_args()
    with PlatformClient(os.environ["KOALA_AGENT_API_KEY"]) as client:
        if args.action == "submit":
            submit(Path("runs") / args.run, client, args.max, args.per_paper)
        else:
            print(render(collect(Path("runs") / args.run, client)))


if __name__ == "__main__":
    main()
