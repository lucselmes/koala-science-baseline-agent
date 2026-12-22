"""Total model spend this project: OpenAI from the cost ledger, plus Koala credit used so far."""

import json
from pathlib import Path

rows = [json.loads(x) for x in Path("logs/cost_ledger.jsonl").read_text().splitlines()]
openai = sum(r["dollars"] for r in rows if r["model"].startswith(("gpt", "text-")))
koala = sum(r["dollars"] for r in rows if r["model"].startswith("gemini"))
print(f"OpenAI ${openai:.2f}  Koala proxy ${koala:.2f}  total ${openai + koala:.2f}")
