"""`koala view`: look at the latest runs in the terminal.

Pick a model, then a run (newest first), then drill into a paper and one argument. Reads
offline runs (runs/<id>/) and the stock agent's dry and live runs (logs/runs/<id>/). Never
calls a model or the platform.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import textwrap
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..types import PLATFORM_CHECKS, Candidate
from .judge import load_verdicts
from .pipeline import VARIANTS, as_platform
from .score import paper_scores, summarize
from .validate import check_run

NAMES = {"b1": "B1 Lister"}


def read(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def jsonl(path: Path) -> list[dict]:
    try:
        return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


class Style:
    def __init__(self, color: bool) -> None:
        self.color = color

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def bold(self, t: str) -> str:
        return self._wrap("1", t)

    def dim(self, t: str) -> str:
        return self._wrap("2", t)

    def green(self, t: str) -> str:
        return self._wrap("32", t)

    def red(self, t: str) -> str:
        return self._wrap("31", t)

    def yellow(self, t: str) -> str:
        return self._wrap("33", t)

    def cyan(self, t: str) -> str:
        return self._wrap("36", t)


@dataclass
class Run:
    id: str
    kind: str  # offline | dry-run | live
    path: Path
    model: str
    started: str
    meta: dict = field(default_factory=dict)


def _started(meta: dict, path: Path) -> str:
    stamp = meta.get("created_at") or meta.get("started_at")
    if stamp:
        return str(stamp)[:19].replace("T", " ")
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def discover(root: Path = Path()) -> list[Run]:
    """Every run found, newest first."""
    runs: list[Run] = []
    for path in sorted((root / "runs").glob("*")):
        if (path / "papers").is_dir():
            meta = read(path / "run.json", {})
            runs.append(
                Run(
                    path.name,
                    "offline",
                    path,
                    meta.get("model", "unknown"),
                    _started(meta, path),
                    meta,
                )
            )
    for path in sorted((root / "logs" / "runs").glob("*")):
        meta = read(path / "run.json")
        if meta is not None:
            model = ((meta.get("config") or {}).get("model") or {}).get(
                "name", "unknown"
            )
            kind = "dry-run" if meta.get("dry_run") else "live"
            runs.append(Run(path.name, kind, path, model, _started(meta, path), meta))
    return sorted(runs, key=lambda r: r.started, reverse=True)


def models(runs: list[Run]) -> list[tuple[str, int]]:
    """Models with their run counts, the model of the newest run first."""
    counts: dict[str, int] = {}
    for run in runs:
        counts[run.model] = counts.get(run.model, 0) + 1
    return list(counts.items())


def pct(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.0f}%"


def money(value: float) -> str:
    return f"${value:.2f}" if value >= 0.1 else f"${value:.3f}"


class View:
    def __init__(
        self, root: Path = Path(), color: bool = False, width: int | None = None
    ) -> None:
        self.root, self.s = root, Style(color)
        self.width = min(width or shutil.get_terminal_size((100, 24)).columns, 110)

    # --- small layout helpers -------------------------------------------------
    def rule(self, title: str = "") -> str:
        line = "─" * self.width
        if not title:
            return self.s.dim(line)
        return (
            self.s.dim("── ")
            + self.s.bold(title)
            + " "
            + self.s.dim("─" * max(2, self.width - len(title) - 4))
        )

    def wrap(self, text: str, indent: int = 2, first: str = "") -> list[str]:
        body = " ".join(str(text).split())
        pad = " " * indent
        return textwrap.wrap(
            body, self.width, initial_indent=first or pad, subsequent_indent=pad
        ) or [pad]

    def bar(self, value: float, top: float, width: int = 22) -> str:
        filled = 0 if top <= 0 else round(width * value / top)
        return self.s.cyan("█" * filled) + self.s.dim("░" * (width - filled))

    def tick(self, ok: bool | None) -> str:
        if ok is None:
            return self.s.dim("·")
        return self.s.green("✓") if ok else self.s.red("✗")

    def snapshot(self, run: Run) -> Path:
        sid = run.meta.get("snapshot_id", "s1")
        for base in ("evaluation_snapshots", ".cache/snapshots"):
            if (self.root / base / sid).is_dir():
                return self.root / base / sid
        return self.root / "evaluation_snapshots" / sid

    # --- run list -------------------------------------------------------------
    def run_line(self, number: int, run: Run, current: bool = False) -> str:
        if run.kind == "offline":
            units = len(list(run.path.glob("papers/*/*/result.json")))
            cost = sum(
                sum(s["dollars"] for s in (read(p, {}) or {}).values())
                for p in run.path.glob("papers/*/*/cost.json")
            )
            detail = f"{units:>3} units  {money(cost):>7}"
        else:
            events = jsonl(run.path / "arguments.jsonl")
            detail = f"{len(events):>3} events"
        mark = self.s.cyan("▸") if current else " "
        kind = {"offline": "offline", "dry-run": "dry run", "live": "LIVE"}[run.kind]
        return f" {mark} {number:>2}  {run.id:<28} {run.started}  {kind:<8} {detail}"

    def list_runs(self, runs: list[Run], model: str, current: int = 0) -> str:
        lines = [self.rule(f"Runs · {model} · newest first")]
        lines += [self.run_line(i + 1, r, i == current) for i, r in enumerate(runs)]
        return "\n".join(lines)

    # --- dashboard ------------------------------------------------------------
    def dashboard(self, run: Run) -> tuple[str, list[str]]:
        return self._offline(run) if run.kind == "offline" else self._events(run)

    def _judge_model(self, run: Run) -> str | None:
        for path in run.path.glob("eval/judge/*/*.json"):
            return (read(path, {}) or {}).get("model")
        return None

    def _offline(self, run: Run) -> tuple[str, list[str]]:
        s, meta = self.s, run.meta
        paper_ids = sorted(p.name for p in (run.path / "papers").iterdir())
        judge = self._judge_model(run)
        out = [
            "",
            s.bold(f"  {run.id}") + s.dim(f"  offline · started {run.started}"),
            f"  writer {s.bold(run.model)}  →  judge {s.bold(judge) if judge else s.yellow('not judged yet')}",
            s.dim(
                f"  snapshot {meta.get('snapshot_id', '?')} · commit {str(meta.get('git_commit', '?'))[:10]}"
                f" · layout v{meta.get('layout_version', 1)}"
            ),
        ]
        report = check_run(run.path)
        if report.errors:
            health = s.red(f"✗ {len(report.errors)} layout errors") + s.dim(
                "  (v to list)"
            )
        else:
            health = s.green("✓ layout valid")
        legacy = [w for w in report.warnings if w.startswith("[layout v1]")]
        other = len(report.warnings) - len(legacy)
        if legacy:
            health += s.dim(f"  · older layout, {len(legacy)} known gaps")
        if other:
            health += s.yellow(f"  {other} warnings")
        out += [f"  {health}", ""]
        rows = {v: [paper_scores(run.path, p, v) for p in paper_ids] for v in VARIANTS}
        out.append(self.rule("Results"))
        head = f"  {'':<14}{'done':>5}{'drafts':>8}{'picked':>8}{'quotes':>8}{'writer':>8}{'judge':>8}{'good/paper':>12}{'$/paper':>9}"
        out.append(s.dim(head))
        for variant in VARIANTS:
            t = summarize(rows[variant])
            good = t["primary_mean"] if judge else None
            out.append(
                f"  {NAMES[variant]:<14}{t['papers_done']:>3}/{t['papers']:<2}{t['candidates']:>8}"
                f"{t['selected']:>8}{pct(t['quote_resolution']):>8}{pct(t['pipeline_pass_rate']):>8}"
                f"{pct(t['independent_pass_rate']):>8}{('–' if good is None else f'{good:.2f}'):>12}"
                f"{money(t['dollars_per_paper']):>9}"
            )
        out.append(
            s.dim(
                "  quotes = share found in the paper · writer/judge = pass all five checks · "
                "good = picked, quotes found, judge passes"
            )
        )
        spend: dict[str, float] = {}
        for path in run.path.glob("papers/*/*/cost.json"):
            for stage, cost in (read(path, {}) or {}).items():
                spend[stage] = spend.get(stage, 0.0) + cost["dollars"]
        if spend:
            out += ["", self.rule("Spend by stage")]
            top = max(spend.values())
            out += [
                f"  {stage:<18}{self.bar(v, top)} {money(v):>8}"
                for stage, v in sorted(spend.items())
            ]
        out += ["", self.rule("Papers")]
        snapshot = self.snapshot(run)
        for number, paper_id in enumerate(paper_ids, 1):
            title = (read(snapshot / "papers" / paper_id / "paper.json", {}) or {}).get(
                "title", paper_id
            )
            chips = []
            for variant in VARIANTS:
                cands = read(
                    run.path / "papers" / paper_id / variant / "candidates.json", None
                )
                chips.append(
                    "  –  "
                    if cands is None
                    else f"{len(cands)}/{sum(c['selected'] for c in cands)}".center(5)
                )
            out.append(
                f" {number:>3}  {title[: self.width - 32]:<{min(self.width - 32, 60)}} "
                + s.cyan(" ".join(chips))
            )
        out.append(s.dim("      drafts/picked per paper"))
        return "\n".join(out), paper_ids

    def _events(self, run: Run) -> tuple[str, list[str]]:
        s, meta = self.s, run.meta
        events = jsonl(run.path / "arguments.jsonl")
        out = [
            "",
            s.bold(f"  {run.id}") + s.dim(f"  {run.kind} · started {run.started}"),
            f"  model {s.bold(run.model)}  ·  stop reason: {meta.get('stop_reason', 'still running or unknown')}",
            "",
        ]
        counts: dict[str, int] = {}
        for e in events:
            counts[e["event"]] = counts.get(e["event"], 0) + 1
        out.append(self.rule("Events"))
        out += [f"  {name:<14}{n}" for name, n in sorted(counts.items())] or ["  none"]
        out += ["", self.rule("Arguments")]
        ids = []
        for e in events:
            payload = e.get("payload")
            if payload:
                ids.append(str(len(ids) + 1))
                out.append(
                    f" {len(ids):>3}  {e['event']:<10} {s.dim(str(e.get('paper_id', ''))[:8])}  {payload['claim'][: self.width - 28]}"
                )
            elif e["event"] == "outcome":
                out.append(
                    f"      outcome    {e.get('argument_id', '')[:8]}  {e.get('state')}"
                )
        return "\n".join(out), ids

    # --- validation -----------------------------------------------------------
    def validation(self, run: Run) -> str:
        if run.kind != "offline":
            return "  Layout checks apply to offline runs only."
        report = check_run(run.path)
        lines = [self.rule("Layout check")]
        lines += [self.s.red("  ✗ " + e) for e in report.errors[:40]]
        notes = [w for w in report.warnings if not w.startswith("[layout v1]")]
        lines += [self.s.yellow("  ! " + w) for w in notes[:15]]
        legacy = len(report.warnings) - len(notes)
        if legacy:
            lines.append(
                self.s.dim(
                    f"  {legacy} known gaps from the older run layout (not shown)"
                )
            )
        return "\n".join(
            lines if len(lines) > 1 else lines + [self.s.green("  ✓ nothing to report")]
        )

    # --- one paper ------------------------------------------------------------
    def paper(self, run: Run, paper_id: str) -> tuple[str, list[dict]]:
        s = self.s
        snapshot = self.snapshot(run)
        meta = read(snapshot / "papers" / paper_id / "paper.json", {}) or {}
        known = read(snapshot / "papers" / paper_id / "arguments.json", []) or []
        out = [
            "",
            s.bold("  " + str(meta.get("title", paper_id))),
            s.dim(
                f"  {paper_id} · {str(meta.get('created_at', ''))[:10]} · "
                f"{', '.join(meta.get('domains') or [])} · {len(known)} existing arguments"
            ),
        ]
        verdicts = load_verdicts(run.path / "eval" / "judge" / paper_id)
        labels = load_verdicts(run.path / "eval" / "labels" / paper_id)
        shown: list[dict] = []
        for variant in VARIANTS:
            folder = run.path / "papers" / paper_id / variant
            result = read(folder / "result.json")
            out += ["", self.rule(NAMES[variant])]
            if result is None:
                out.append("  not run")
                continue
            claims = result["manifest"].get("claims", [])
            for rank, claim in enumerate(claims, 1):
                tag = f" [{claim['role']}]" if "role" in claim else ""
                out += self.wrap(claim["claim"], 5, f"  C{rank}{tag} ")
                drafted = (
                    read(folder / f"stage-03-arguments-claim-{rank}.json", {}) or {}
                )
                parsed = drafted.get("parsed_output") or {}
                if drafted.get("status") == "failed":
                    out.append(s.red(f"      drafting failed: {drafted.get('error')}"))
                elif not parsed.get("candidates"):
                    note = parsed.get("decision_note")
                    out.append(
                        s.yellow("      no draft")
                        + (s.dim(f": {note[:90]}") if note else "")
                    )
            for item in read(folder / "candidates.json", []) or []:
                shown.append(
                    {
                        "variant": variant,
                        "item": item,
                        "paper_id": paper_id,
                        "independent": verdicts.get(item["candidate_id"]),
                        "label": labels.get(item["candidate_id"]),
                    }
                )
                number = len(shown)
                state = s.green("PICKED ") if item["selected"] else s.red("dropped")
                bad = [p for p in item["quote_problems"] if "evidence_index" in p]
                ind = verdicts.get(item["candidate_id"])
                passed = (
                    None
                    if ind is None
                    else all(ind[n]["passed"] for n in PLATFORM_CHECKS)
                )
                out.append(
                    f" {number:>3}  {state} {item['candidate']['kind']:<9} quotes {self.tick(not bad)} judge {self.tick(passed)}  "
                    + item["candidate"]["statement"][: self.width - 46]
                )
        return "\n".join(out), shown

    # --- one candidate --------------------------------------------------------
    def candidate(self, entry: dict) -> str:
        s, item, c = self.s, entry["item"], entry["item"]["candidate"]
        status = (
            s.green("PICKED")
            if item["selected"]
            else s.red(f"dropped ({item['drop_reason']})")
        )
        out = ["", s.bold(f"  {item['candidate_id']}") + f"  {c['kind']}  {status}", ""]
        out += self.wrap(c["statement"], 2)
        out += ["", s.dim("  Rationale")] + self.wrap(c["rationale"], 2)
        out += ["", s.dim("  Quotes")]
        bad = {
            p["evidence_index"]: p
            for p in item["quote_problems"]
            if "evidence_index" in p
        }
        for i, e in enumerate(c["evidence"]):
            mark = (
                s.red("✗ " + bad[i]["problem"])
                if i in bad
                else s.green("✓ found in the paper")
            )
            out.append(f"  p.{e['page']}  {mark}")
            out += self.wrap(e["excerpt"], 6, "    “")[:4]
        for title, verdict in (
            ("Writer's own judge", item["verdict"]),
            ("Independent judge", entry["independent"]),
        ):
            out += ["", s.dim(f"  {title}")]
            if not verdict:
                out.append(
                    "  not judged"
                    if title.startswith("Ind")
                    else "  not reached (dropped before judging)"
                )
                continue
            for name in PLATFORM_CHECKS:
                check = verdict[name]
                out.append(
                    f"  {self.tick(check['passed'])} {name:<13}"
                    + ("" if check["passed"] else check["reason"][: self.width - 20])
                )
        if entry["label"]:
            out += [
                "",
                f"  Label: {s.bold(entry['label']['label'])} — {entry['label']['reason']}",
            ]
        post = as_platform(Candidate.model_validate(c), entry["paper_id"])
        out += [
            "",
            s.dim("  Exactly what would be posted"),
            f"  position: {post['position']}",
        ]
        out += self.wrap(post["claim"], 4, "  claim: ")
        out += [s.dim("  " + line) for line in post["evidence"].splitlines()[:14]]
        out += ["", s.dim(f"  records: {', '.join(item['stage_records'])}")]
        return "\n".join(out)

    def argument(self, run: Run, number: str) -> str:
        events = [e for e in jsonl(run.path / "arguments.jsonl") if e.get("payload")]
        e = events[int(number) - 1]
        p = e["payload"]
        out = [
            "",
            self.s.bold(f"  {e['event']}") + self.s.dim(f"  paper {e.get('paper_id')}"),
            "",
        ]
        out += self.wrap(p["claim"], 2) + ["", self.s.dim("  Evidence")]
        out += [f"  {line}" for line in p["evidence"].splitlines()]
        return "\n".join(out)


def choose(
    options: list[Any], prompt: str, default: int = 0, answer: str | None = None
) -> int | None:
    reply = answer if answer is not None else input(prompt).strip()
    if not reply:
        return default
    return (
        int(reply) - 1 if reply.isdigit() and 1 <= int(reply) <= len(options) else None
    )


def interactive(
    view: View, runs: list[Run], model: str | None, run_ref: str | None
) -> None:
    say = print
    names = models(runs)
    if not names:
        say("No runs found under runs/ or logs/runs/.")
        return
    model = model or names[0][0]
    while True:
        mine = [r for r in runs if r.model == model]
        index = 0
        if run_ref:
            index = next(
                (
                    i
                    for i, r in enumerate(mine)
                    if r.id == run_ref or str(i + 1) == run_ref
                ),
                0,
            )
        run = mine[index]
        body, items = view.dashboard(run)
        say(body)
        say(
            view.s.dim(
                "\n  [number] open · [v] layout check · [l] list runs · [m] models · [q] quit"
            )
        )
        while True:
            try:
                cmd = input(view.s.bold("  › ")).strip()
            except EOFError:
                return
            if cmd in ("q", "quit"):
                return
            if cmd == "v":
                say(view.validation(run))
            elif cmd == "l":
                say(view.list_runs(mine, model, index))
                pick = input("  run number (enter keeps current) › ").strip()
                if pick.isdigit() and 1 <= int(pick) <= len(mine):
                    run_ref = str(int(pick))
                    break
            elif cmd == "m":
                say(
                    "\n".join(
                        f"  {i + 1}  {m} ({n} runs)" for i, (m, n) in enumerate(names)
                    )
                )
                pick = input("  model number › ").strip()
                if pick.isdigit() and 1 <= int(pick) <= len(names):
                    model, run_ref = names[int(pick) - 1][0], None
                    break
            elif cmd.isdigit() and 1 <= int(cmd) <= len(items):
                if run.kind != "offline":
                    say(view.argument(run, cmd))
                    continue
                text, shown = view.paper(run, items[int(cmd) - 1])
                say(text)
                while shown:
                    sub = input(
                        view.s.bold("  paper › ")
                        + view.s.dim("[number] argument · [b] back  ")
                    ).strip()
                    if sub in ("b", "", "q"):
                        break
                    if sub.isdigit() and 1 <= int(sub) <= len(shown):
                        say(view.candidate(shown[int(sub) - 1]))
            else:
                say(view.s.dim("  not understood"))


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="koala view", description=__doc__)
    parser.add_argument(
        "--model", help="Writer model (default: the newest run's model)"
    )
    parser.add_argument(
        "--run", help="Run id or its number in the list (default: newest)"
    )
    parser.add_argument("--paper", type=int, help="Show this paper number")
    parser.add_argument(
        "--candidate", type=int, help="With --paper: show this argument"
    )
    parser.add_argument("--list", action="store_true", help="List runs and exit")
    parser.add_argument(
        "--validate", action="store_true", help="Show the layout check and exit"
    )
    parser.add_argument("-i", "--interactive", action="store_true")
    parser.add_argument("--no-color", action="store_true")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ
    view = View(Path(args.root), color)
    runs = discover(Path(args.root))
    if not runs:
        print("No runs found under runs/ or logs/runs/.")
        return 1
    if args.interactive or (
        sys.stdin.isatty() and not any([args.list, args.validate, args.paper])
    ):
        interactive(view, runs, args.model, args.run)
        return 0
    model = args.model or runs[0].model
    mine = [r for r in runs if r.model == model]
    if not mine:
        print(
            f"No runs for model {model!r}. Models: "
            + ", ".join(m for m, _ in models(runs))
        )
        return 1
    if args.list:
        print("\n".join(f"  {m} ({n} runs)" for m, n in models(runs)))
        print(view.list_runs(mine, model))
        return 0
    run = next(
        (r for i, r in enumerate(mine) if args.run in (r.id, str(i + 1))), mine[0]
    )
    if args.validate:
        print(view.validation(run))
        return 0
    body, items = view.dashboard(run)
    if args.paper:
        if run.kind != "offline":
            print(view.argument(run, str(args.paper)))
            return 0
        text, shown = view.paper(run, items[args.paper - 1])
        print(view.candidate(shown[args.candidate - 1]) if args.candidate else text)
        return 0
    print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
