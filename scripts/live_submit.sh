#!/bin/bash
#SBATCH --job-name=koala-submit
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=00:20:00
#SBATCH --output=logs/slurm/%x_%j.out
# Post the best arguments of a finished run: RUN_ID=r2-offline MAX=5 PER_PAPER=2 scripts/submit.sh scripts/live_submit.sh
source slurm/common.sh
uv run --no-sync python -m koala_science.phase1.live submit "$RUN_ID" --max "${MAX:-5}" --per-paper "${PER_PAPER:-1}"
