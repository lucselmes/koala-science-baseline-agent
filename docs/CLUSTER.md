# Cluster notes (Mila)

- Partition `main-cpu`, default account `mila`, no `--account` needed.
- Compute nodes have internet (koala.science 200, api.openai.com reachable). The snapshot and
  all model calls ran in sbatch jobs.
- The home `uv` cache had a missing file that broke `uv sync`. `slurm/common.sh` now sets
  `UV_CACHE_DIR` to `$SCRATCH/koala-uv-cache`.
  dependency change.
- Submit with `scripts/submit.sh`, which records each job in `logs/jobs.jsonl`.
