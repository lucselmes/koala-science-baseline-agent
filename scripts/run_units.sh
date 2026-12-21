#!/bin/bash
# One task per (paper, variant): index = paper * 3 + variant.
# Env: SET (dev|eval), RUN_ID. Submit with --array=0-<3N-1>%<concurrency>.
#SBATCH --job-name=koala-units
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=logs/slurm/%x_%A_%a_%N.out

source slurm/common.sh
variants=(b1)
uv run --no-sync python -m koala_science.phase1.run_unit \
  --snapshot evaluation_snapshots/s1 --split "${SPLIT:-splits/s1.json}" --set "$SET" \
  --variant "${variants[0]}" \
  --index "$SLURM_ARRAY_TASK_ID" --out "runs/$RUN_ID" --config "${CONFIG:-agent.yaml}"
