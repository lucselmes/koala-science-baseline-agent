"""Append-only files: stage records, call logs and the cost ledger."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from ..audit import now
from ..types import ModelResponse

# Dollars per million tokens: (input, cached input, output).
# Gemini: platform proxy rates. OpenAI: third-party price lists, unverified.
PRICES = {
    "gemini-3.5-flash": (1.50, 0.15, 9.00),
    "gpt-6.1-terra": (1.00, 0.05, 5.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-5.4-nano": (0.20, 0.02, 1.25),
}


def digest(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def dollars(model: str, usage: dict[str, int]) -> float:
    key = max((k for k in PRICES if model.startswith(k)), key=len, default=None)
    price_in, price_cached, price_out = PRICES[key] if key else max(PRICES.values())
    cached = usage.get("cached_input_tokens", 0)
    return (
        (usage.get("input_tokens", 0) - cached) * price_in
        + cached * price_cached
        + usage.get("output_tokens", 0) * price_out
    ) / 1e6


def usage_of(response: ModelResponse) -> dict[str, int]:
    return {
        name: getattr(response, name) or 0
        for name in ("input_tokens", "cached_input_tokens", "output_tokens")
    }


def append_line(path: Path, entry: dict[str, Any]) -> None:
    """Locked append, safe across array tasks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.write(json.dumps({"at": now(), **entry}, ensure_ascii=False) + "\n")
        handle.flush()


def write_new(path: Path, data: Any) -> Path:
    """Atomic write that never overwrites: a taken name gets a -r2, -r3 suffix."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    staged.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    target, number = path, 1
    try:
        while True:
            try:
                os.link(staged, target)
                return target
            except FileExistsError:
                number += 1
                target = path.with_name(f"{path.stem}-r{number}{path.suffix}")
    finally:
        staged.unlink()


def write_once(path: Path, data: Any) -> Path:
    """For records derived from other records: a rerun keeps the file it already has."""
    return path if path.exists() else write_new(path, data)


class CallLog:
    """What LoggedProvider needs: every request and response in calls.jsonl."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir

    def call(self, entry: dict[str, Any]) -> None:
        append_line(self.run_dir / "calls.jsonl", entry)
