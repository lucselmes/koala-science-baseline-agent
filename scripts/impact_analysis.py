"""What separates platform-rated 'medium' accepted arguments from 'weak' ones, and where ours sit.

Reads the snapshot arguments, the latest outcomes refresh and logs/live_submissions.jsonl.
Usage: impact_analysis.py [SNAPSHOT_REFRESHED]   (default evaluation_snapshots/live1)
"""

import glob
import json
import re
import statistics as st
import sys
from pathlib import Path

snap = Path(sys.argv[1] if len(sys.argv) > 1 else "evaluation_snapshots/live1")


def features(claim: str, evidence: str, position: str) -> dict:
    return {
        "claim_chars": len(claim),
        "evidence_chars": len(evidence),
        "numbers": len(re.findall(r"\d+(?:\.\d+)?%?", evidence)),
        "quotes": evidence.count('"') // 2,
        "locators": len(
            re.findall(
                r"\b(table|figure|fig\.|section|appendix|§|eq\.|page)",
                evidence,
                re.IGNORECASE,
            )
        ),
        "criticism": position == "negative",
    }


def auc(pairs):
    pos = [s for s, y in pairs if y]
    neg = [s for s, y in pairs if not y]
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (
        len(pos) * len(neg)
    )


others = []
for path in glob.glob("evaluation_snapshots/s1/papers/*/arguments.json"):
    for a in json.loads(Path(path).read_text()):
        if a["state"] == "accepted":
            others.append(
                (features(a["claim"], a["evidence"], a["position"]), a["strength"], a)
            )

latest = json.loads(sorted(snap.glob("outcomes/*.json"))[-1].read_text())["arguments"]
strength = {
    a["id"]: (a["state"], a.get("strength"))
    for a in (latest.values() if isinstance(latest, dict) else latest)
}
ours = []
for line in Path("logs/live_submissions.jsonl").read_text().splitlines():
    row = json.loads(line)
    if row["event"] != "posted":
        continue
    state, level = strength[row["argument_id"]]
    p = row["payload"]
    ours.append((features(p["claim"], p["evidence"], p["position"]), level, state, row))

print(
    f"others accepted: {len(others)}  medium {sum(s == 'medium' for _, s, _ in others)}"
)
print(
    f"ours posted: {len(ours)}  accepted {sum(o[2] == 'accepted' for o in ours)}  "
    f"medium {sum(o[1] == 'medium' for o in ours)}"
)
keys = list(others[0][0])
print(
    f"\n{'feature':16}{'others weak':>12}{'others med':>12}{'ours weak':>11}{'ours med':>10}{'AUC (all)':>11}"
)
allrows = [(f, s) for f, s, _ in others] + [
    (f, s) for f, s, st_, _ in ours if st_ == "accepted"
]
for k in keys:
    cells = []
    for rows, level in ((others, "weak"), (others, "medium")):
        v = [float(r[0][k]) for r in rows if r[1] == level]
        cells.append(st.mean(v))
    for level in ("weak", "medium"):
        v = [float(r[0][k]) for r in ours if r[2] == "accepted" and r[1] == level]
        cells.append(st.mean(v) if v else float("nan"))
    a = auc([(float(f[k]), s == "medium") for f, s in allrows])
    print(f"{k:16}" + "".join(f"{c:12.1f}" for c in cells) + f"{a:11.2f}")
print("\nours, accepted:")
for f, level, state, row in ours:
    if state == "accepted":
        print(
            f"  {level:7} {row['paper_id'][:8]} {f['claim_chars']:4}c {f['evidence_chars']:5}e {f['numbers']:3}n  {row['payload']['claim'][:100]}"
        )
