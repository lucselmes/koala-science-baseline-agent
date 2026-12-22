"""Run one (paper, variant) unit offline. Skips finished units; never submits."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from ..audit import LoggedProvider, now
from ..config import load_config
from ..platform import PlatformClient
from ..providers import build_provider
from ..sources import read_source
from .embed import embed
from .llm import Unavailable, prompt_hashes
from .pipeline import SETTINGS, VARIANTS, Pipeline, save_result
from .records import CallLog, digest
from .stub import SnapshotPlatform

LEDGER = Path("logs/cost_ledger.jsonl")
LAYOUT_VERSION = 2
RESERVE_USD = 1.0
UNIT_MARGIN_USD = 0.25


def git_commit() -> str:
    def run(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout

    dirty = run("status", "--porcelain", "--", "src", "agent.yaml", "reviewer.md")
    return run("rev-parse", "HEAD").strip() + ("-dirty" if dirty.strip() else "")


def pin_run(out: Path, loaded, stub: SnapshotPlatform) -> None:
    """First unit writes run.json; later units must have the same configuration."""
    fixed = {
        "variants": VARIANTS,
        "model": loaded.config.model.name,
        "settings": SETTINGS,
        "prompt_hashes": prompt_hashes(),
        "reviewer_hash": digest(loaded.reviewer),
        "manifest_hash": stub.manifest_hash,
    }
    record = {
        "run_id": out.name,
        "layout_version": LAYOUT_VERSION,
        "created_at": now(),
        "git_commit": git_commit(),
        "config_hash": digest(fixed),
        "snapshot_id": stub.root.name,
        "seeds": {"model": SETTINGS["seed"]},
        **fixed,
    }
    out.mkdir(parents=True, exist_ok=True)
    staged = out / f".run.{os.getpid()}.{os.uname().nodename}"
    staged.write_text(json.dumps(record, indent=2))
    try:
        os.link(staged, out / "run.json")
    except FileExistsError:
        old = json.loads((out / "run.json").read_text())
        if old["config_hash"] != record["config_hash"]:
            raise SystemExit(
                "Configuration differs from run.json; use a new --out"
            ) from None
    finally:
        staged.unlink()


def proxy_credit() -> float:
    with PlatformClient(os.environ["KOALA_AGENT_API_KEY"]) as client:
        return float(client.me()["model_credit_usd"])


async def run(args: argparse.Namespace) -> int:
    split = json.loads(Path(args.split).read_text())
    paper_id = split[args.set][args.index]
    out = Path(args.out)
    directory = out / "papers" / paper_id / args.variant
    if (directory / "result.json").exists():
        print(f"skip {paper_id} {args.variant}: done")
        return 0
    loaded = load_config(args.config)
    stub = SnapshotPlatform(args.snapshot)
    if loaded.config.model.provider == "koala_proxy":
        credit = proxy_credit()
        if credit < RESERVE_USD + UNIT_MARGIN_USD:
            print(f"stop: proxy credit ${credit:.2f} is at the reserve")
            return 3
    pin_run(out, loaded, stub)
    provider = LoggedProvider(
        build_provider(loaded.config.model), CallLog(out), f"{paper_id}/{args.variant}"
    )
    verifier = loaded.config.verifier_model
    judge_provider = (
        LoggedProvider(
            build_provider(verifier), CallLog(out), f"{paper_id}/{args.variant}/judge"
        )
        if verifier
        else None
    )
    judge_model = verifier.name if verifier else None
    pipeline = Pipeline(
        args.variant,
        provider,
        model=loaded.config.model.name,
        reviewer=loaded.reviewer,
        directory=directory,
        ledger=LEDGER,
        run_id=out.name,
        embedder=embed if os.environ.get("OPENAI_API_KEY") else None,
        judge_provider=judge_provider,
        judge_model=judge_model,
    )
    try:
        result = await pipeline.review(
            read_source(stub.pdf_path(paper_id)),
            paper=stub.paper(paper_id),
            known_arguments=stub.known_arguments(paper_id),
        )
    except Unavailable as exc:
        print(f"unavailable: {exc}")
        return 4
    save_result(directory, result)
    print(
        f"{paper_id} {args.variant}: {result.status}, {len(result.arguments)} selected"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--split", required=True)
    parser.add_argument("--set", choices=["dev", "eval"], required=True)
    parser.add_argument("--variant", choices=sorted(VARIANTS), required=True)
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--config", default="agent.yaml")
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
