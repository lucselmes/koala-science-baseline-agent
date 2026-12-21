#!/bin/bash
# One task per paper. Env: SET, RUN_ID, MODE (candidates|calibrate|label).
# Calibration covers every snapshot paper: use SET=all with splits/s1-all.json.
#SBATCH --job-name=koala-judge
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=logs/slurm/%x_%A_%a_%N.out

source slurm/common.sh
uv run --no-sync python -m koala_science.phase1.judge "$MODE" \
  --snapshot evaluation_snapshots/s1 --split "${SPLIT:-splits/s1.json}" --set "$SET" \
  --index "$SLURM_ARRAY_TASK_ID" --out "runs/$RUN_ID" --config "${CONFIG:-agent.yaml}"
