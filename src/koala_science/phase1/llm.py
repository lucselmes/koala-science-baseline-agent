"""One stage call: fixed request layout, one logged repair, one record per call."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..providers import ProviderError
from ..runner import PLATFORM_CHECKS_TEXT
from ..types import Message, ModelProvider, ModelRequest, StrictModel
from .records import append_line, digest, dollars, usage_of, write_new

PROMPTS = Path(__file__).parent / "prompts"
VERSION = "v2"
RETRY_WAITS = (5, 20, 60)


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.{VERSION}.md").read_text(encoding="utf-8").strip()


def prompt_hashes() -> dict[str, str]:
    return {p.name: digest(p.read_text()) for p in sorted(PROMPTS.glob("*.md"))}


def system_prompt(reviewer: str | None = None) -> str:
    """reviewer.md steers the agents; the independent judge gets the checks only."""
    text = f"{prompt('system')}\n\n{PLATFORM_CHECKS_TEXT}"
    return f"{text}\nReviewer instructions:\n{reviewer}" if reviewer else text


class Unavailable(RuntimeError):
    """The model service failed (credit, key, rate limit, outage). Rerun later."""


LEDGER = Path("logs/cost_ledger.jsonl")


def check_cap() -> None:
    """Refuse an OpenAI call once ledger spend reaches OPENAI_CAP_USD (unset means 0)."""
    cap = float(os.environ.get("OPENAI_CAP_USD", "0"))
    rows = LEDGER.read_text().splitlines() if LEDGER.exists() else []
    spent = sum(
        r["dollars"]
        for r in map(json.loads, rows)
        if r["model"].startswith(("gpt", "text-"))
    )
    if spent >= cap:
        raise Unavailable(f"OpenAI spend ${spent:.2f} reached the cap ${cap:.2f}")


class Caller:
    def __init__(
        self,
        provider: ModelProvider,
        *,
        model: str,
        system: str,
        paper_block: str,
        directory: Path,
        ledger: Path,
        meta: dict[str, Any],
        settings: dict[str, Any],
        sleep: Callable = asyncio.sleep,
    ) -> None:
        self.provider, self.model, self.system = provider, model, system
        self.paper_block, self.directory, self.ledger = paper_block, directory, ledger
        self.meta, self.settings, self.sleep = meta, settings, sleep

    async def _send(self, request: ModelRequest):
        for wait in (*RETRY_WAITS, None):
            try:
                return await self.provider.generate(request)
            except ProviderError as exc:
                if not exc.retryable or wait is None:
                    raise
                await self.sleep(wait)

    async def call(
        self,
        name: str,
        stage: str,
        schema: type[StrictModel],
        task: dict[str, Any],
        check: Callable[[Any], None] | None = None,
        claim_id: str | None = None,
        upstream: list[str] | None = None,
    ) -> tuple[Any, str]:
        """Return (parsed output or None, record file name)."""
        messages = [
            Message(role="system", content=self.system),
            Message(
                role="user",
                content=self.paper_block + json.dumps(task, ensure_ascii=False)[1:],
            ),
        ]
        prompt_digest = digest([m.model_dump() for m in messages])
        # A rerun reuses a finished call with the identical prompt and pays nothing.
        for path in sorted(self.directory.glob(f"{name}*.json")):
            old = json.loads(path.read_text())
            if (
                old.get("status") == "complete"
                and old.get("prompt_digest") == prompt_digest
            ):
                return schema.model_validate(old["parsed_output"]), path.name

        record: dict[str, Any] = {
            "stage": stage,
            **{k: v for k, v in self.meta.items() if k != "inputs"},
            "claim_id": claim_id,
            "inputs": {**self.meta["inputs"], "upstream_records": upstream or []},
            "prompt_digest": prompt_digest,
            "model": self.model,
            "settings": self.settings,
            "task": task,
            "raw_response": None,
            "parsed_output": None,
            "usage": {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0},
            "attempts": [],
            "status": "failed",
            "error": None,
        }
        started, result = time.monotonic(), None
        for attempt in range(2):
            request = ModelRequest(
                model=self.model,
                messages=messages,
                output_schema=schema.model_json_schema(),
                max_output_tokens=self.settings["max_output_tokens"],
                timeout_seconds=self.settings.get("timeout_seconds", 300),
                temperature=self.settings.get("temperature"),
                seed=self.settings.get("seed"),
                thinking_level=self.settings.get("thinking_level"),
            )
            try:
                if self.model.startswith("gpt"):
                    check_cap()
                response = await self._send(request)
            except ProviderError as exc:
                record.update(
                    error=exc.public_message, seconds=time.monotonic() - started
                )
                if exc.status_code is None and not exc.retryable:
                    break  # blocked or truncated output: a model failure, kept as data
                write_new(self.directory / f"{name}.json", record)
                raise Unavailable(exc.public_message) from exc
            usage = usage_of(response)
            for key, value in usage.items():
                record["usage"][key] += value
            append_line(
                self.ledger,
                {
                    **self.meta,
                    "stage": stage,
                    "model": response.model,
                    **usage,
                    "dollars": dollars(self.model, usage),
                },
            )
            record.update(model=response.model, raw_response=response.text)
            try:
                result = schema.model_validate_json(response.text)
                if check:
                    check(result)
            except (ValidationError, ValueError) as exc:
                problem = str(exc)[:1000]
                record["attempts"].append(
                    {"raw_response": response.text, "error": problem}
                )
                result = None
                record["error"] = problem
                messages = messages[:2] + [
                    Message(
                        role="user",
                        content=f"The response failed validation: {problem}\nReturn a fresh valid JSON object for the original task and schema.",
                    )
                ]
                continue
            record.update(
                parsed_output=result.model_dump(), status="complete", error=None
            )
            break
        record["seconds"] = round(time.monotonic() - started, 3)
        record["dollars"] = dollars(self.model, record["usage"])
        path = write_new(self.directory / f"{name}.json", record)
        return result, path.name
