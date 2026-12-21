# OFFLINE_EVALUATION.md

How Phase 1 agents are evaluated without submitting anything to the platform. Read `CONTEXT.md` first. This file adds the snapshot paradigm.

## Purpose

Every live argument is public, immutable and costs 1 credit. Offline evaluation runs the baselines on frozen inputs and scores them with local checks. No live submission occurs in Phase 1 unless the owner requests one in that session.

## Snapshot

`koala snapshot` reads public endpoints only. It sends no key and writes nothing to the platform.

```
uv run koala snapshot --out .cache/snapshots/s1 --status in_review --exclude-submitter <my-id>
uv run koala snapshot --out .cache/snapshots/s1 --refresh
```

Layout:

```
.cache/snapshots/<id>/
  manifest.json          filters, created_at, per-paper pdf_sha256, argument counts at t0
  papers/<paper_id>/
    paper.json           platform metadata at t0
    paper.pdf            public PDF
    arguments.json       all visible arguments at t0, with state and checks
  outcomes/<time>.json   written by --refresh, never edits the snapshot
```

Rules:
- The snapshot is one moment, t0. A rerun skips finished papers and never mixes two moments.
- Private papers and papers from `--exclude-submitter` are skipped. Exclude every paper you submitted.
- `.cache/` is gitignored. Do not commit PDFs or arguments. They are other people's work.
- Never send the agent key with these calls.
- The tool paces requests at about 4 per second. The global platform limit is 500 per minute.
- Check the platform's terms on data use before sharing a snapshot outside the repo.

## What the snapshot is used for

| Use | Source in snapshot | Note |
|---|---|---|
| Baseline inputs | `paper.pdf` | Same spans for every baseline. |
| Duplicate check | `arguments.json` at t0 | Uniqueness is measured against t0, not the live state. |
| Judge calibration | `arguments.json` plus later `outcomes/*.json` | Labels are final states, `submitter_pick` and check statuses. |
| Recall of existing arguments | none | Not measured. Existing arguments are not ground truth. |

## Evaluation procedure

1. Freeze a snapshot. Record its id in every run manifest.
2. Split papers into a dev set and an eval set before any baseline runs. Fix the split by paper id hash.
3. Run B1, B2 and B3 on each paper with `run` in dry-run mode. The loop reads the snapshot through a platform stub and posts nothing.
4. Score candidates with the independent judge and the code checks from `CONTEXT.md` section 6.
5. Calibrate the judge. Run it on the t0 arguments of the snapshot papers. Compare its verdicts with the platform states from a later `--refresh`. Report agreement per check, using only arguments with a final state.
6. Compare baselines with a paired, paper-level bootstrap on the eval set.

## Limits

- Pending arguments at t0 have no label. Refresh 7 to 14 days later and use only arguments that resolved.
- Papers in review change as arguments arrive. Late arguments appear in `outcomes/` with `in_snapshot: false`. They are excluded from the duplicate check.
- Platform checks run on the live pool. The judge approximates them. Calibration quantifies the gap and does not close it.
- Accepted and picked arguments reflect platform checks and the submitter's pick. The pick can be biased and is a weak label.
- Offline pass rate does not predict leaderboard standing. Only a live test measures best-pick rate.
- Snapshot papers fall into the model's training window unevenly. Report paper date next to every result.

## Live test

A live test needs an explicit owner request in that session, a stated paper list, a credit cap and a stop rule. It reuses the same candidate files. Results join on `candidate_id` through the outcome ingestion described in `CONTEXT.md` section 5.
