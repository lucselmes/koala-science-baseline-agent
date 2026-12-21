"""Tune the hybrid (word overlap + embedding) similarity to known arguments.

Labels: the independent judge's uniqueness verdict on drafts that passed the quote check,
from runs iter2..iter5 (iteration papers only). Prints AUC for each signal and the blend.
Usage: tune_similarity.py [run ...]
"""

import json
import sys
from pathlib import Path

from koala_science.phase1.embed import cosine, embed
from koala_science.phase1.similarity import known_similarity

SNAP = Path("evaluation_snapshots/s1/papers")
runs = sys.argv[1:] or ["iter2", "iter3", "iter4", "iter5"]


def auc(rows):
    pos = [s for s, y in rows if y]
    neg = [s for s, y in rows if not y]
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (
        len(pos) * len(neg)
    )


items = []
for pdir in SNAP.iterdir():
    known = [
        a["claim"]
        for a in json.loads((pdir / "arguments.json").read_text())
        if a.get("state") != "rejected"
    ]
    for run in runs:
        for variant in ("b1",):
            path = Path(f"runs/{run}/papers/{pdir.name}/{variant}/candidates.json")
            if not path.exists():
                continue
            for c in json.loads(path.read_text()):
                verdict = c.get("verdict")
                if not verdict:
                    continue
                items.append(
                    (
                        c["candidate"]["statement"],
                        known,
                        not verdict["uniqueness"]["passed"],
                    )
                )
texts = sorted({s for s, _, _ in items} | {k for _, ks, _ in items for k in ks})
vectors = dict(zip(texts, embed(texts), strict=True))
rows = []
for statement, known, dup in items:
    lex = known_similarity(statement, known)
    sem = max((cosine(vectors[statement], vectors[k]) for k in known), default=0.0)
    rows.append((lex, sem, dup))
print(len(rows), "drafts", sum(r[2] for r in rows), "duplicates")
print("word overlap AUC", round(auc([(a, d) for a, _, d in rows]), 3))
print("embedding    AUC", round(auc([(b, d) for _, b, d in rows]), 3))
lmax = max(r[0] for r in rows)
smin, smax = min(r[1] for r in rows), max(r[1] for r in rows)
for w in (0.0, 0.25, 0.5, 0.75, 1.0):
    blend = [
        (w * a / lmax + (1 - w) * (b - smin) / (smax - smin), d) for a, b, d in rows
    ]
    print(f"blend weight on words {w:.2f}: AUC {auc(blend):.3f}")
print("lexical max", round(lmax, 3), "embedding range", round(smin, 3), round(smax, 3))
blend = [(0.5 * a / 0.156 + 0.5 * b / 0.823, d) for a, b, d in rows]
for t in (0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
    hi = [d for s, d in blend if s >= t]
    print(
        f"hybrid >= {t}: flagged {len(hi)}, judged duplicates {sum(hi)}, missed {34 - sum(hi)}"
    )
