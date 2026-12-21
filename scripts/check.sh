#!/bin/bash
# Sanity gate, then scores. Env: SET, RUN_ID, STEP (check|score).
#SBATCH --job-name=koala-check
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=logs/slurm/%x_%j_%a.out

source slurm/common.sh
args=(--split "${SPLIT:-splits/s1.json}" --set "$SET" --out "runs/$RUN_ID")
if [[ ${STEP:-check} == check ]]; then
  uv run --no-sync python -m koala_science.phase1.check "${args[@]}" ${FIRST:+--first "$FIRST"}
else
  uv run --no-sync python -m koala_science.phase1.score --snapshot evaluation_snapshots/s1 "${args[@]}"
fi
