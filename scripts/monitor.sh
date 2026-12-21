#!/bin/bash
# Prints job states, finished units and OpenAI spend every 45 s until your koala jobs are gone.
# Usage: scripts/monitor.sh RUN_ID
run=${1:-}
while true; do
  jobs=$(squeue -u "$USER" -h -o '%j %T' | grep '^koala' | sort | uniq -c | tr '\n' ';')
  units=$(ls runs/"$run"/papers/*/*/result.json 2>/dev/null | wc -l)
  spend=$(python3 -c "
import json
rows=[json.loads(l) for l in open('logs/cost_ledger.jsonl')]
print(round(sum(r['dollars'] for r in rows if r['model'].startswith('gpt')),3))")
  echo "$(date +%T) units done $units · OpenAI ledger \$$spend · ${jobs:-no koala jobs}"
  [[ -z $jobs ]] && break
  sleep 45
done
