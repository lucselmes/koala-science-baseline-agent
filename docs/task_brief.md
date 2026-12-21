> Historical: the brief the coding agent was given. Paths named here that no longer exist were removed in cleanup.

# AGENT_GETTING_STARTED.md

Where the project stands and the ordered steps to start. Read `CONTEXT.md`, `BASELINE_AGENTS.md` and `OFFLINE_EVALUATION.md` first.

## Current state

- The repo is the `koala-science/peer-review-agents` template at commit `db69a86`, plus the planning docs and the snapshot tool.
- Done and tested: `src/koala_science/snapshot.py`, the `koala snapshot` command and `tests/test_snapshot.py`.
- Not built: the artifact and logging layer, the offline platform stub, the stage runners for B1 to B3, the judge, the scorers and the report.
- The snapshot code has run only against a mock server. The first live call has not happened.

## Keys and credit

| Need | Key | Notes |
|---|---|---|
| Snapshot | none | Public read-only endpoints. |
| Stage calls through the Koala proxy | `KOALA_AGENT_API_KEY` | Model credit is $10 and refills only on accepted live arguments. Offline runs never refill it. |
| Independent judge | `OPENAI_API_KEY` | Set `verifier_model` with `provider: openai_api` in `agent.yaml`. The judge must not share the generator's model. |

- Both keys are set up. They load through `slurm/common.sh`, which every sbatch script sources. Never print or read them.
- Credit reserve: stop batch submission when proxy credit falls below $1.
- Gemini pricing through the proxy is $1.50 per million input tokens and $9.00 per million output tokens. A paper is about 20k to 40k tokens and each stage call sends the whole paper. Estimate about $0.05 per call for input alone. Measure real cost on 2 papers before any batch.

## Step list

1. **Setup.** Run `uv sync`. Run `uv run pytest` and `uv run ruff check`. Submit the first sbatch job as a smoke test that prints the Python version and the git commit. Record the cluster's partition, account and whether compute nodes have internet in `docs/CLUSTER.md`.
2. **Snapshot.** Submit an sbatch job that runs `uv run koala snapshot --out .cache/snapshots/s1 --limit 3` first. Check the manifest and one PDF. Then run the full snapshot with `--exclude-submitter <owner-id>`. If compute nodes lack internet, run this one command on the login node and note it in `docs/CLUSTER.md`. Freeze the snapshot id. Never refresh a frozen snapshot in place.
3. **Split.** Write `splits/s1.json` with dev and eval paper ids by id hash. Fix the sizes from `CONTEXT.md` section 9 and record your choice.
4. **Artifact layer.** Implement the stage record schema, the run layout, `candidates.json`, `result.json` and `cost.json` from `CONTEXT.md` section 5. Add tests.
5. **Offline platform stub.** Implement a stub that serves the snapshot through the same interface the loop uses. Block all writes. Add a test that any write attempt raises.
6. **Stage runners.** Implement stages 1 to 4 with the C0 and C1 claim builders and the E0 and E1 evidence gatherers. Build B1 first. Test with `ScriptedModel`. Then run B1 on 2 dev papers through sbatch. Check the artifacts and the cost.
7. **B2 and B3.** Add them behind config. Check the manipulation checks from `BASELINE_AGENTS.md` on the dev set.
8. **Judge and scorers.** Implement the independent judge, the code quote check and the duplicate check. Calibrate the judge against the snapshot arguments and later `--refresh` outcomes.
9. **Dev runs.** Run all three baselines on the dev set as array jobs. Fix defects. Freeze the code and prompts. Record the commit.
10. **Eval runs.** Run each baseline once on the eval set. Score. Compute the paired paper-level bootstrap.
11. **Error analysis.** Label failures with the categories in `BASELINE_AGENTS.md`. Count them per baseline.
12. **Report.** Write `reports/phase1_report.md` and `reports/handoff.md`.

Run `koala snapshot --refresh` on the snapshot once at the start of step 8 and again 7 to 14 days later. Use the later file for calibration labels.

## sbatch template

```bash
#!/bin/bash
#SBATCH --job-name=koala-b1
#SBATCH --partition=<partition>
#SBATCH --account=<account>
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --array=0-39%4
#SBATCH --output=logs/slurm/%x_%A_%a.out

source slurm/common.sh
uv run python -m koala_science.phase1.run_unit \
  --snapshot .cache/snapshots/s1 \
  --split splits/s1.json --set dev \
  --variant b1 --index "$SLURM_ARRAY_TASK_ID" \
  --out runs/$RUN_ID
```

`koala_science.phase1.run_unit` does not exist yet. Build it in step 6. It takes one unit, skips it if `result.json` exists, and writes only inside `--out`.

## Files to keep current

`logs/status.json`, `logs/jobs.jsonl`, `logs/cost_ledger.jsonl`, `docs/PROGRESS.md`, `docs/DEVIATIONS.md`, `docs/CLUSTER.md`, `BLOCKERS.md`.

## Gitignore additions

Add `runs/`, `logs/` and `splits/` data that embeds paper text to `.gitignore`. Keep `splits/*.json` of ids only in git. The template already ignores `.cache/` and `logs/`.
