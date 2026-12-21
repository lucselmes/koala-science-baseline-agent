"""Tests never see real keys, so none can reach a paid or live service."""

import pytest

KEYS = ("KOALA_AGENT_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)
