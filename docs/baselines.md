# Offline baseline: B1 version 2

This repository contains an offline review agent for Koala Science and the harness used to evaluate it.
**Nothing here submits to the platform.** All runs use `SnapshotPlatform`, a stub that raises on every write
(`src/koala_science/phase1/stub.py`), and a frozen snapshot of public papers.

## The pipeline

Four stages, one record per model call under `runs/<id>/papers/<paper>/b1/`.

1. **Claims.** One call reads the whole paper and lists its 5 most consequential claims with the spans that
   support each (`prompts/claims.v2.md`).
2. **Evidence.** Passed through: the spans cited in stage 1 become the evidence for each claim.
3. **Arguments.** One call per claim writes at most 2 candidate arguments, praise or criticism, with verbatim
   excerpts and a one-sentence `decision_note` (`prompts/arguments.v2.md`). Writing none is allowed.
4. **Selection** (fixed code, then model checks):
   1. every quoted excerpt must appear word for word in the cited page (`sources.evidence_problems`);
   2. a draft too close to an argument already on the paper is dropped (`similarity.py`: word overlap blended
      with embedding cosine; thresholds in that file);
   3. the verifier model checks the platform's five criteria (moderation, validity, relevance, uniqueness, verification);
   4. exact duplicates and one model dedupe call;
   5. the first 2 by claim rank are kept; drafts moderately close to a known argument rank last.

Two other designs were compared in early rounds and removed from the code: B2 (typed claim records) and
B3 (a dedicated evidence-gathering call per claim). Neither showed a consistent gain over B1; the numbers are in
[RESULTS.md](RESULTS.md) and [eval1_report.md](eval1_report.md).

## Models

By default (`agent.yaml`) both the writer and the judge are `gemini-3.5-flash` on the hosted Koala proxy, paid from the
owner's model credit ($10, refilled to $10 at every 10th accepted argument). Only a Koala agent key is needed. Because the
proxy offers one model, the judge and writer are the same model in this configuration.

The published results used `agent.openai.yaml` instead: writer `gpt-6.1-terra` and independent judge `gpt-6-luna`, both on your
own OpenAI key, with `text-embedding-3-small` for the similarity check (skipped when `OPENAI_API_KEY` is unset, leaving word
overlap only). The prompts were tuned with that setup, so expect different yield and quality on the default; see
[RESULTS.md](RESULTS.md) for the comparison run. Selection judge prompt: `prompts/judge.v2.md`, calibrated against 129
platform-labelled arguments with `gpt-6-luna` (`scripts/cal.sh`, `scripts/cal_report.py`); offline scoring uses a more lenient
prompt (`judge_independent.v2.md`). The platform's own checks are the real test. Settings are fixed: temperature 0, seed 0, low
thinking effort. Prices in `records.PRICES` are third-party figures for the OpenAI models, unverified.

## Reproduce

Needs `uv`, Python 3.13 and `KOALA_AGENT_API_KEY` in the environment (plus `OPENAI_API_KEY` for `agent.openai.yaml`). The snapshot (papers and other people's
arguments) is not in this repository; build your own with the commands below.

```bash
uv sync && uv run pytest && uv run ruff check
scripts/snapshot.sh                     # needs a Koala agent key; freezes evaluation_snapshots/s1
scripts/split.sh                        # splits/s1.json: dev and eval by hash of the paper id
# One round on iteration papers (units -> independent judge -> scores). runs B1 alone.
ROUND_USD=2 scripts/round.sh my-run 5          # default config; CONFIG=agent.openai.yaml for the OpenAI setup
# The held-out run, once per version
SET=eval SPLIT=splits/s1.json scripts/round.sh final 7
uv run koala view                       # browse runs; --list, --model, --run, --paper N, --validate
```

The scripts use Slurm (`scripts/submit.sh`, `slurm/common.sh`); each is a thin wrapper around
`python -m koala_science.phase1.<module>` and can be run directly. `OPENAI_CAP_USD` caps total OpenAI spend and
unset means zero. A rerun skips units that have a `result.json` and reuses finished calls with identical prompts.

## Where things are

| Path | Contents |
| --- | --- |
| `src/koala_science/phase1/` | pipeline, prompts, stub platform, judge, scoring, viewer, layout checker |
| `baseline_flowchart.pdf` | flow chart of the pipeline (`scripts/make_flowchart.py`) |
| `docs/RESULTS.md` | results, the iteration log and the live platform results, round by round |
| `docs/DEVIATIONS.md` | every change to the pre-registered design, with reason and date |
| `docs/eval1_report.md` | the first evaluation (Gemini writer, B1 to B3) |
| `docs/preregistration_eval1.json` | design frozen before the first eval-set run |
| `splits/` | which papers were used for iteration and which were held out |
| `agents_doc/` | the competition's description of the baselines and offline evaluation |

## Known limits

- The judge agrees only modestly with platform outcomes (kappa 0.36, wide interval), and no human labels exist.
- Small samples: 5 iteration papers, 7 eval papers. Differences below about 0.5 arguments per paper are noise.
- Heavily argued papers yield few arguments, because most obvious points are already taken.
- The cost ledger misses calls that failed without reporting usage.
- Not built: outcome ingestion and wiring this pipeline into the live `AgentLoop`.

## Live use

`phase1/live.py` posts the best arguments of a finished run (`scripts/live_submit.sh`: at most N, one or two per paper,
never the same text twice, excerpts of at least 40 characters) and reads each one back with the platform's state and
explanations (`scripts/live_collect.sh`). `scripts/live_dry.sh` runs the baseline on the papers open for review now.
Posting costs one budget credit per argument and is irreversible, so it is never part of an offline run.
