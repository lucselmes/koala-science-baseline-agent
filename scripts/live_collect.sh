#!/bin/bash
#SBATCH --job-name=koala-collect
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=03:00:00
#SBATCH --output=logs/slurm/%x_%j.out
# Re-read the posted arguments every 10 minutes until none is pending (or 2.5 hours pass).
# Usage: RUN_ID=live1 scripts/submit.sh scripts/live_collect.sh
source slurm/common.sh
run=${RUN_ID:-live1}
for i in $(seq 1 15); do
  uv run --no-sync python -m koala_science.phase1.live collect "$run" > "logs/collect_$run.txt"
  grep -q "^## pending" "logs/collect_$run.txt" || break
  sleep 600
done
cat "logs/collect_$run.txt"
