#!/bin/bash
# Calibrate the independent judge against platform outcomes on all 14 snapshot papers.
# Usage: scripts/cal.sh RUN_ID    (prints the agreement table when the jobs finish)
set -euo pipefail
cd "$(dirname "$0")/.."
run=$1
export CONFIG=agent.phase1-strong.yaml SET=all RUN_ID=$run MODE=calibrate SPLIT=splits/s1-all.json SNAPSHOT_ID=s1
export OPENAI_CAP_USD=$(python3 -c "
import json
rows=[json.loads(l) for l in open('logs/cost_ledger.jsonl')]
print(round(sum(r['dollars'] for r in rows if r['model'].startswith(('gpt','text-')))+${CAL_USD:-1.0},2))")
scripts/submit.sh --array=0-13%7 scripts/judge.sh
