#!/bin/bash
# One offline iteration on the writer: units -> independent judge -> scores.
# Usage: scripts/round.sh RUN_ID NUM_PAPERS   (env: SPLIT, ROUND_USD cap on new OpenAI spend)
set -euo pipefail
cd "$(dirname "$0")/.."
run=$1; n=$2
export CONFIG=${CONFIG:-agent.phase1.yaml} SET=${SET:-dev} RUN_ID=$run SPLIT=${SPLIT:-splits/s1-iter.json}
export SNAPSHOT_ID=s1 MODE=candidates
export OPENAI_CAP_USD=$(python3 -c "
import json
rows=[json.loads(l) for l in open('logs/cost_ledger.jsonl')]
print(round(sum(r['dollars'] for r in rows if r['model'].startswith('gpt'))+${ROUND_USD:-1.0},2))")
u=$(scripts/submit.sh --array=0-$((n-1))%3 scripts/run_units.sh)
j=$(scripts/submit.sh --dependency=afterok:"$u" --array=0-$((n-1))%3 scripts/judge.sh)
c=$(STEP=score scripts/submit.sh --dependency=afterok:"$j" scripts/check.sh)
echo "round $run: units $u -> judge $j -> score $c (OpenAI cap \$$OPENAI_CAP_USD)"
