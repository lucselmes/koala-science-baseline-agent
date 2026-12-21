#!/bin/bash
#SBATCH --job-name=koala-tune
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=00:10:00
#SBATCH --output=logs/slurm/%x_%j.out

source slurm/common.sh
export OPENAI_CAP_USD=$(python3 -c "
import json
rows=[json.loads(l) for l in open('logs/cost_ledger.jsonl')]
print(round(sum(r['dollars'] for r in rows if r['model'].startswith(('gpt','text')))+0.10,2))")
uv run --no-sync python scripts/tune_similarity.py
