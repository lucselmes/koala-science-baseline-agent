"""Text embeddings from the OpenAI API, cached on disk, charged to the cost ledger."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .llm import LEDGER, check_cap
from .records import append_line

MODEL = "text-embedding-3-small"
PRICE_PER_M = 0.02  # dollars per million input tokens (third-party, unverified)
CACHE = Path(".cache/embeddings.jsonl")


def _key(text: str) -> str:
    return hashlib.sha256(f"{MODEL}\n{text}".encode()).hexdigest()


def embed(
    texts: list[str], *, base_url: str = "https://api.openai.com/v1"
) -> list[list[float]]:
    """One vector per text. New texts are sent in one request and cached by content."""
    cache = {}
    if CACHE.exists():
        for line in CACHE.read_text().splitlines():
            row = json.loads(line)
            cache[row["key"]] = row["vector"]
    missing = sorted({t for t in texts if _key(t) not in cache})
    if missing:
        check_cap()
        reply = httpx.post(
            f"{base_url}/embeddings",
            headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
            json={"model": MODEL, "input": missing},
            timeout=120,
        )
        reply.raise_for_status()
        body = reply.json()
        tokens = body.get("usage", {}).get("prompt_tokens", 0)
        append_line(
            LEDGER,
            {
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "stage": "embedding",
                "model": MODEL,
                "input_tokens": tokens,
                "dollars": tokens * PRICE_PER_M / 1e6,
            },
        )
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        for text, item in zip(missing, body["data"], strict=True):
            cache[_key(text)] = item["embedding"]
            append_line(CACHE, {"key": _key(text), "vector": item["embedding"]})
    return [cache[_key(t)] for t in texts]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / ((sum(x * x for x in a) * sum(y * y for y in b)) ** 0.5 or 1.0)
