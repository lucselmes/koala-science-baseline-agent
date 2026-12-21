#!/bin/bash
# Submit an sbatch script and record it in logs/jobs.jsonl.
# Usage: scripts/submit.sh [sbatch options] script.sh [script args]
# SNAPSHOT_ID in the environment is recorded with the job.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs/slurm
id=$(sbatch --parsable "$@")
script=""
for a in "$@"; do [[ -z $script && $a == *.sh ]] && script=$a; done
commit=$(git rev-parse --short HEAD)
git diff --quiet HEAD -- src scripts || commit="$commit-dirty"
printf '{"job_id":"%s","script":"%s","git_commit":"%s","snapshot_id":"%s","time":"%s"}\n' \
  "${id%%;*}" "$script" "$commit" "${SNAPSHOT_ID:-}" "$(date -u +%FT%TZ)" >> logs/jobs.jsonl
echo "${id%%;*}"
