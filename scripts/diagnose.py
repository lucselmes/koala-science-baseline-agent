"""Where drafts are lost in a run, and why. Usage: diagnose.py runs/<id>"""

import collections
import glob
import json
import sys
from pathlib import Path

run = sys.argv[1]
for v in ("b1",):
    drop, problems, quotes, bad = collections.Counter(), collections.Counter(), 0, 0
    for f in glob.glob(f"{run}/papers/*/{v}/candidates.json"):
        for c in json.loads(Path(f).read_text()):
            drop[c["drop_reason"] or "PICKED"] += 1
            for p in c["quote_problems"]:
                problems[p["problem"][:46]] += 1
            quotes += len(c["candidate"]["evidence"])
            bad += len([p for p in c["quote_problems"] if "evidence_index" in p])
    print(
        f"\n== {v}: drops {dict(drop)}\n   quotes {quotes - bad}/{quotes} resolve; problems {dict(problems)}"
    )
fails = collections.Counter()
for f in glob.glob(f"{run}/papers/*/*/stage-*.json"):
    r = json.loads(Path(f).read_text())
    if r.get("attempts"):
        fails[
            (
                f.split("/")[-2],
                r["stage"],
                r["status"],
                (r["attempts"][0]["error"] or "")[:70],
            )
        ] += 1
print("\n== validation failures on first attempt (variant, stage, final status, error)")
for k, n in fails.most_common(12):
    print(" ", n, k)
empty = collections.Counter()
calls = collections.Counter()
for f in glob.glob(f"{run}/papers/*/*/stage-03-*.json"):
    r = json.loads(Path(f).read_text())
    calls[f.split("/")[-2]] += 1
    if r["status"] == "complete" and not r["parsed_output"]["candidates"]:
        empty[f.split("/")[-2]] += 1
print("\n== stage-3 calls with no draft:", {v: f"{empty[v]}/{calls[v]}" for v in calls})
