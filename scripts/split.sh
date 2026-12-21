#!/bin/bash
#SBATCH --job-name=koala-split
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --output=logs/slurm/%x_%j_%a.out

source slurm/common.sh
uv run --no-sync python -m koala_science.phase1.split --snapshot evaluation_snapshots/s1 \
  --dev 2 --eval 7 --max-chars 200000 --out splits/s1.json
cat splits/s1.json
uv run --no-sync koala snapshot --out evaluation_snapshots/s1 --refresh | tail -2
