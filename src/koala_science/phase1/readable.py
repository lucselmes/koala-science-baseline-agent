"""Human-readable view of a run: one Markdown file per paper, an index and a vetting sheet.

Output goes to <run>/eval/readable/. Nothing here calls a model. It contains other people's
paper text, so it stays out of git with the rest of runs/.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from ..sources import read_source
from ..types import PLATFORM_CHECKS, Candidate
from .judge import load_verdicts
from .pipeline import VARIANTS, as_platform

NAMES = {"b1": "B1 Lister"}


def read(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def one_line(text: str, limit: int | None = None) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if limit is None or len(text) <= limit else text[: limit - 1] + "…"


def verdict_line(verdict: dict | None) -> str:
    if not verdict:
        return "not judged"
    return " ".join(
        f"{n} {'✅' if verdict[n]['passed'] else '❌'}" for n in PLATFORM_CHECKS
    )


def verdict_reasons(verdict: dict | None) -> list[str]:
    return [
        f"  - **{n}**: {one_line(verdict[n]['reason'])}"
        for n in PLATFORM_CHECKS
        if verdict and not verdict[n]["passed"]
    ]


def unit_section(
    run: Path, paper_id: str, variant: str, spans: dict, verdicts: dict, labels: dict
):
    folder = run / "papers" / paper_id / variant
    out = [f"## {NAMES[variant]}", ""]
    result = read(folder / "result.json")
    if result is None:
        return out + ["_Not run._", ""]
    cost = read(folder / "cost.json", {})
    out.append(
        f"Status **{result['status']}** · {len(result['arguments'])} selected · "
        f"${sum(s['dollars'] for s in cost.values()):.3f} · "
        f"{int(sum(s['calls'] for s in cost.values()))} calls · "
        f"[records]({folder.as_posix()})"
    )
    out.append("")
    claims = result["manifest"].get("claims", [])
    candidates = read(folder / "candidates.json", [])
    out += ["### Claims and evidence", ""]
    for rank, claim in enumerate(claims, 1):
        out.append(f"**Claim {rank}.** {one_line(claim['claim'])}")
        out.append(f"- Why it matters: {one_line(claim['why_it_matters'])}")
        if "role" in claim:
            out.append(
                f"- Type: {claim['claim_type']} · role: **{claim['role']}** · "
                f"scope: {one_line(claim['scope'])}"
            )
            out.append(f"- Stated support: {one_line(claim['stated_support'])}")
        evidence = read(folder / f"stage-02-evidence-claim-{rank}.json", {})
        output = evidence.get("parsed_output") or {}
        bundle = output.get("bundle") or output.get("items") or []
        out.append(f"- Evidence ({evidence.get('status', 'missing')}):")
        for item in bundle:
            span = spans.get(item["span_id"])
            role = f"[{item['role']}] " if "role" in item else ""
            note = f" — {one_line(item['note'])}" if item.get("note") else ""
            out.append(
                f"  - p.{item.get('page') or (span.page if span else '?')} {role}{note}"
            )
            if span:
                out.append(f"    > {one_line(span.text, 220)}")
        draft = read(folder / f"stage-03-arguments-claim-{rank}.json", {})
        parsed = draft.get("parsed_output") or {}
        if draft.get("status") == "failed":
            out.append(f"- Drafting **failed**: {draft.get('error')}")
        elif not parsed.get("candidates"):
            note = parsed.get("decision_note")
            out.append(
                "- Drafting produced **no candidate**"
                + (f": {one_line(note)}" if note else ".")
            )
        elif parsed.get("decision_note"):
            out.append(f"- Drafting note: {one_line(parsed['decision_note'])}")
        out.append("")
    out += ["### Candidates", ""]
    if not candidates:
        out += ["_No candidates._", ""]
    for item in candidates:
        c = item["candidate"]
        state = (
            "✅ SELECTED" if item["selected"] else f"✖ dropped ({item['drop_reason']})"
        )
        out += [f"#### {item['candidate_id']} — {c['kind'].upper()} — {state}", ""]
        out += [
            f"**Statement:** {c['statement']}",
            "",
            f"**Rationale:** {c['rationale']}",
            "",
        ]
        out.append("**Quotes:**")
        bad = {
            p["evidence_index"]: p
            for p in item["quote_problems"]
            if "evidence_index" in p
        }
        for i, e in enumerate(c["evidence"]):
            mark = f"❌ {bad[i]['problem']}" if i in bad else "✅ found in the paper"
            out.append(f"- p.{e['page']} {mark}\n  > {one_line(e['excerpt'])}")
        if c["limitations"]:
            out.append(f"\n**Scope:** {one_line(' '.join(c['limitations']))}")
        out += ["", "| judge | checks |", "|---|---|"]
        out.append(f"| writer's own judge | {verdict_line(item['verdict'])} |")
        independent = verdicts.get(item["candidate_id"])
        out.append(f"| independent judge | {verdict_line(independent)} |")
        out.append("")
        out += verdict_reasons(independent)
        if item["verdict"]:
            out += [
                f"  - (writer's judge) **{n}**: {one_line(item['verdict'][n]['reason'])}"
                for n in PLATFORM_CHECKS
                if not item["verdict"][n]["passed"]
            ]
        label = labels.get(item["candidate_id"])
        if label:
            out.append(f"- Label: **{label['label']}** — {one_line(label['reason'])}")
        post = as_platform(Candidate.model_validate(c), paper_id)
        out += ["", "<details><summary>Exactly what would be posted</summary>", ""]
        out += [f"Position: {post['position']}", "", f"Claim: {post['claim']}", ""]
        out += ["Evidence:", "", "```text", post["evidence"], "```", "</details>", ""]
    return out


def build(run: Path, snapshot: Path) -> Path:
    target = run / "eval" / "readable"
    target.mkdir(parents=True, exist_ok=True)
    manifest = read(run / "run.json", {})
    rows, sheet, index = [], [], []
    for paper_dir in sorted((run / "papers").iterdir()):
        paper_id = paper_dir.name
        meta = read(snapshot / "papers" / paper_id / "paper.json", {})
        known = read(snapshot / "papers" / paper_id / "arguments.json", [])
        source = read_source(snapshot / "papers" / paper_id / "paper.pdf")
        spans = {s.id: s for s in source.spans}
        verdicts = load_verdicts(run / "eval" / "judge" / paper_id)
        labels = load_verdicts(run / "eval" / "labels" / paper_id)
        posted = str(meta.get("created_at", ""))[:10]
        domains = ", ".join(meta.get("domains") or [])
        accepted = sum(a["state"] == "accepted" for a in known)
        summary = f"`{paper_id}` · posted {posted} · {domains} · {len(known)} existing arguments"
        summary += f" ({accepted} accepted) at snapshot"
        pdf = (snapshot / "papers" / paper_id / "paper.pdf").as_posix()
        lines = [
            f"# {meta.get('title', paper_id)}",
            "",
            summary,
            "",
            f"[Back to index](index.md) · PDF: `{pdf}`",
            "",
            f"> {one_line(meta.get('abstract') or '', 700)}",
            "",
        ]
        row = {}
        for variant in VARIANTS:
            lines += unit_section(run, paper_id, variant, spans, verdicts, labels)
            candidates = read(
                run / "papers" / paper_id / variant / "candidates.json", []
            )
            cost = read(run / "papers" / paper_id / variant / "cost.json", {})
            row[variant] = (
                len(candidates),
                sum(c["selected"] for c in candidates),
                sum(s["dollars"] for s in cost.values()),
            )
            for c in candidates:
                verdict = verdicts.get(c["candidate_id"])
                sheet.append(
                    {
                        "candidate_id": c["candidate_id"],
                        "paper": meta.get("title", paper_id)[:60],
                        "variant": variant,
                        "kind": c["candidate"]["kind"],
                        "selected": c["selected"],
                        "drop_reason": c["drop_reason"] or "",
                        "quotes_ok": not [
                            p for p in c["quote_problems"] if "evidence_index" in p
                        ],
                        "independent_passes_all": bool(verdict)
                        and all(verdict[n]["passed"] for n in PLATFORM_CHECKS),
                        "statement": c["candidate"]["statement"],
                        "human_grade_1to5": "",
                        "human_would_post_yes_no": "",
                        "human_notes": "",
                    }
                )
        (target / f"{paper_id[:8]}.md").write_text("\n".join(lines) + "\n")
        rows.append((paper_id, meta, row))
    header = (
        f"Snapshot `{manifest.get('snapshot_id')}` · commit `{manifest.get('git_commit')}`"
        f" · writer `{manifest.get('model')}`"
    )
    index += [
        f"# Run {run.name}",
        "",
        header,
        "",
        "Each cell is candidates / selected / dollars. Open a paper to read the arguments.",
        "",
        "| paper | posted | B1 |",
        "|---|---|---|",
    ]
    for paper_id, meta, row in rows:
        cells = [f"{n} / {s} / ${d:.2f}" for n, s, d in (row[v] for v in VARIANTS)]
        index.append(
            f"| [{one_line(meta.get('title', paper_id), 60)}]({paper_id[:8]}.md) | "
            f"{str(meta.get('created_at', ''))[:10]} | " + " | ".join(cells) + " |"
        )
    index += [
        "",
        "Grade candidates in `vetting.csv` (columns on the right are blank for you).",
        "",
    ]
    (target / "index.md").write_text("\n".join(index) + "\n")
    with (target / "vetting.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(sheet[0]) if sheet else ["candidate_id"]
        )
        writer.writeheader()
        writer.writerows(sheet)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--snapshot", default="evaluation_snapshots/s1")
    args = parser.parse_args()
    print(build(Path(args.run), Path(args.snapshot)) / "index.md")


if __name__ == "__main__":
    main()
