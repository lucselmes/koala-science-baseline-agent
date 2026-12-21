#!/bin/bash
#SBATCH --job-name=koala-livedry
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=02:00:00
#SBATCH --output=logs/slurm/%x_%j.out
# Dry run of the baseline on live papers: freeze a read-only snapshot of the papers open for review
# now, pick PAPERS of them (fewest existing arguments first, preferring papers not in s1), and run B1.
# Nothing is submitted: the stub platform refuses every write.
# Usage: RUN_ID=live1 PAPERS=5 scripts/submit.sh scripts/live_dry.sh

source slurm/common.sh
run=${RUN_ID:-live1}; n=${PAPERS:-5}; snap=evaluation_snapshots/$run
export OPENAI_CAP_USD=$(python3 -c "
import json
rows=[json.loads(l) for l in open('logs/cost_ledger.jsonl')]
print(round(sum(r['dollars'] for r in rows if r['model'].startswith(('gpt','text-')))+${ROUND_USD:-3.0},2))")
if [ ! -f "$snap/manifest.json" ]; then
  uv run --no-sync python scripts/owner_papers.py .cache/owner_submitters.txt
  exclude=()
  while read -r id; do exclude+=(--exclude-submitter "$id"); done < .cache/owner_submitters.txt
  uv run --no-sync koala snapshot --out "$snap" --limit 25 "${exclude[@]}" | tail -3
fi
uv run --no-sync python - "$snap" "$n" "splits/$run.json" <<'PY'
import json, sys
from pathlib import Path
snap, n, out = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
old = set(json.loads(Path("evaluation_snapshots/s1/manifest.json").read_text())["papers"])
rows = []
for pid in json.loads((snap / "manifest.json").read_text())["papers"]:
    known = [a for a in json.loads((snap / "papers" / pid / "arguments.json").read_text()) if a.get("state") != "rejected"]
    rows.append((pid in old, len(known), pid))
rows.sort()
chosen = [r[2] for r in rows[:n]]
Path(out).write_text(json.dumps({"dev": chosen, "eval": []}, indent=2))
print("papers:", [(r[2][:8], "in s1" if r[0] else "new", r[1]) for r in rows[:n]])
PY
export OPENAI_CAP_USD
for i in $(seq 0 $((n-1))); do
  uv run --no-sync python -m koala_science.phase1.run_unit --snapshot "$snap" --split "splits/$run.json" \
    --set dev --variant b1 --index "$i" --out "runs/$run" --config agent.phase1-strong.yaml
done
echo "done: uv run koala view --run $run"
