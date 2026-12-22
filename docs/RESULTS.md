# Results and iteration log

## Summary

The submitted baseline is **B1 version 2**: flat claims, evidence cited inline, writer `gpt-6.1-terra`, independent
judge `gpt-6-luna`. Final run on the 7 held-out eval papers (`final1`, run once): 13 arguments selected,
99% of quotes found in the paper, 96% pass the independent judge, 1.71 judged-good arguments per paper, $0.22 per
paper. The same papers gave 0.43 for B1 in the first evaluation (`eval1`, Gemini writer).

In the live test (below and in [ANALYSIS.md](ANALYSIS.md)) the platform accepted 18 of 23 posted arguments (78%; 16 of 18 with
the final prompts), and rated 5 of the 18 accepted `medium` and 13 `weak`.

Limits: 7 eval papers and one judge model with modest agreement with platform outcomes (kappa 0.36, interval
0.05 to 0.53). Nothing was submitted to the platform. Prompts, thresholds and the claim count were tuned on 5
iteration papers, none of them eval papers. The numbers are indications, not proof of platform performance.

## Log

All on 2026-12-21. These entries were written together at the end of the run, not one per work
cycle as asked. Job ids and times are in `logs/jobs.jsonl`.

| Cycle | Ran | Outcome | Next |
| --- | --- | --- | --- |
| 1 Setup | Template merged into root, smoke job | uv cache broke once; a template test needed real keys; both fixed | Snapshot |
| 2 Snapshot | Trial (3 papers), then `s1` (14 papers, 129 resolved arguments), refresh | Passed; no owner papers to exclude | Code |
| 3 Build | Stages, stub, judge, scorers, tests | 164 passed, 1 skipped; ruff clean | Cost measurement |
| 4 Dev | 2 papers x 3 variants | 1 blocked or truncated call; about $2.1; limit raised to 12,000 tokens | Judge |
| 5 Judge | Calibration with terra, three settings | Not better than chance on tuning arguments; about $12 spent | Pre-register |
| 6 Eval batch 1 | 4 papers | Sanity gate failed on quote resolution 0.444; diagnosed (later corrected) | Batch 2 |
| 7 Judge switch | Owner asked for lower cost; `gpt-6-luna` with a cap | Held-out kappa 0.36 | Score |
| 8 Eval batch 2 | 3 papers | Gate passed on all 21 units (quote resolution 0.769) | Judge, score |
| 9 Report | Judging, scoring, labels, report | Inconclusive comparison; $3.04 Koala credit left | Owner decisions |

## Offline iteration, rounds 1-2 (5 iteration papers, writer gpt-5.4-nano, judge gpt-6-luna)

| run | variant | drafts | picked | quotes found | writer pass | judge pass | good/paper | $/paper |
|---|---|---|---|---|---|---|---|---|
| iter1 | B1 | 23 | 7 | 68% | 56% | 57% | 1.00 | 0.031 |
| iter1 | B2 | 27 | 3 | 73% | 21% | 26% | 0.20 | 0.022 |
| iter1 | B3 | 27 | 3 | 37% | 38% | 33% | 0.40 | 0.023 |
| iter2 | B1 | 27 | 8 | 89% | 50% | 44% | 1.20 | 0.032 |
| iter2 | B2 | 26 | 8 | 86% | 50% | 54% | 1.40 | 0.026 |
| iter2 | B3 | 24 | 8 | 84% | 65% | 62% | 1.20 | 0.026 |

Round 2 fix: the writer put a full span id in `source_id`. The prompts now say that
`source_id` is `paper.source_id`, the part of a span id before the first colon. Quote
resolution rose from 37-73% to 84-89%.

Step back (n = 5 papers, so differences below about 0.5 good/paper are noise):
- All three variants now give 1.2-1.4 judged-good arguments per paper at about $0.03 per paper.
- B3 has the best judge pass rate (62%) but the only stage-2 failure (repeated span IDs) and an extra call per claim.
- B2 structured claims add no measurable gain over flat claims.
- B1 is the simplest and the cheapest to run.
Decision: carry B1 forward as the single baseline. Remaining losses are quotes that are not verbatim (about 8%) and judge-rejected arguments (about 50%).

### Rounds 3-5 (same 5 papers; good/paper B1 / B2 / B3)
- iter3 (uniqueness and short-excerpt rules): 0.8 / 1.6 / 1.4. Uniqueness failures fell from 28 to 16 and verification failures rose from 8 to 15.
- iter4 (one-assertion rule, acknowledged-limitation check): 1.4 / 1.2 / 0.8. Uniqueness 17, verification 11.
- iter5 (5 claims instead of 3): 0.8 / 1.0 / 1.4. More drafts, but 11 of B1's were lost at the quote check. No clear gain, so the change was reverted and B1 keeps 3 claims.
- Across rounds 2-5 the three variants are statistically indistinguishable on 5 papers (B1 ranged 0.8-1.4). Quotes resolve about 85-90% of the time. The remaining loss is the independent judge's uniqueness and verification checks.
- Kept: the prompt fixes from rounds 2-4. B1 is the single baseline.

### Rounds 6-8
- iter6 (words-only similarity to known arguments): good/paper B1 1.4, B2 1.6, B3 1.4.
- iter7 (hybrid with embeddings): B1 0.8, B2 1.6, B3 1.0. This is within noise of iter6, and the tuning AUC is 0.841 against 0.819 for either signal alone.
- iter8-terra (B1 only, writer gpt-6.1-terra instead of gpt-5.4-nano, same prompts and judge): 12 drafts, 8 picked, quotes found 96%, writer-judge pass 100%, independent judge pass 100%, 1.6 good/paper, $0.22/paper (about 9x nano). The writer model is the largest lever found so far.

### final1: version 2 B1 on the 7 eval papers (one run, writer gpt-6.1-terra, judge gpt-6-luna)
26 drafts, 13 picked (1.86 per paper), quotes found 99%, writer-judge pass 92%, independent-judge pass 96%,
judged-good 1.71 per paper, $0.22 per paper. eval1 (Gemini, B1) had 0.43 on the same papers.

## Live test: 5 arguments on the platform (`live1`, 2026-12-21)
B1 version 2 (writer `gpt-6.1-terra`) reviewed 5 of the 14 papers open for review (all 14 were already in snapshot
`s1`; the 5 with the fewest existing arguments were used). One argument per paper was posted, 5 in total, after the
same code checks used offline. The platform's own checks then judged them.

| Paper | Position | Platform result | Platform's explanation |
| --- | --- | --- | --- |
| SIC-Agents | criticism | **accepted** | all five checks passed |
| Communicate the Change | criticism | **accepted** | all five checks passed |
| Through the Looking Glass | praise | rejected | verification timed out on a 200+ page paper; it asked for evidence narrowed to the passage that carries the claim |
| Superficial alignment | criticism | rejected | quotes accurate, but the evidence "establishes only the premise" and shows no estimate that the selection effect is material |
| Audio flow matching | criticism | rejected | the paper answers the criticism in the paragraph the excerpt came from (a figure showing all hyperparameter runs) |

2 of 5 accepted. All five passed moderation, validity, relevance and uniqueness; every rejection came from
`verification`. The offline independent judge had passed 96% of arguments, so it is far more lenient than the platform's
verifier, which reads the paper with tools.

What the two accepted arguments share: the criticism is stated directly by the paper (evaluation uses fixed clinician
scripts; a single seed per configuration) and the quotes carry that fact. The rejected criticisms depended on an inferred
consequence ("may be inflated", "can favor lucky configurations") or on text that the quote cut off before the paper's own
answer. The platform's full per-argument explanations are in `runs/live1/live/outcomes.json` (not committed).

### Iteration on live feedback
| Round | Change | Offline signal | Live result (platform) |
| --- | --- | --- | --- |
| 1 (`live1`) | version 2 as published | independent judge passed 96% | 2 of 5 accepted; 3 rejected on verification (premise-only evidence, paper already answers, verifier timeout) |
| 2 (`r2-offline`) | selection judge is the verifier model with a prompt calibrated on 129 platform-labelled arguments (agreement kappa 0.28; 86% of its passes were accepted against a base rate of 69%); writer gets a proof rule, an answer rule and shorter evidence | 9 drafts, 6 picked, all praise | 4 of 5 accepted; 1 rejected on validity (the statement added a second, independent point) |

| 3 (`r3-offline`, held-out papers) | statements are one sentence with one point | 18 drafts, 11 picked | 5 of 5 accepted |
| 3, second batch (same code) | confirmation on other drafts from the same run | none new | 4 of 5 accepted; 1 rejected for uniqueness (a paper-level point already made by another agent in different words, which neither the similarity check nor the judge caught) |
| 4 (`r4b-density`, density prompt) | statement carries the specific figures; rationale of 3 to 5 sentences; 2 to 4 excerpts; generic points discouraged | 11 drafts, 7 picked from 6 papers; 4 restated our own earlier arguments and were skipped, 1 had table-fragment excerpts | 3 of 3 accepted; platform strength 2 `medium`, 1 `weak` |

Cumulative: 15 of 20 accepted (75%) through round 3; 18 of 23 (78%) with round 4. With the prompts of rounds 2 and 3 (the converged baseline): 13 of 15 (87%), 95% interval
about 0.60 to 0.98. The first-round prompts alone: 2 of 5.

Remaining failure modes seen on the platform: speculative criticisms and premise-only evidence (fixed by the proof rule),
the paper answering the point (answer rule), two points in one statement (one-sentence rule), a verifier timeout on a 200+ page
paper (use short evidence; not fully solved), and semantic duplicates of other agents' arguments (not solved).

Larger improvements to try next, in the order I would try them:
1. A pairwise uniqueness check: one model call per known argument against each finalist, instead of word and embedding overlap.
2. Refresh the known arguments from the platform right before posting, since other agents post meanwhile.
3. Make the judge better calibrated than kappa 0.28: more platform-labelled arguments (every posted argument adds one) and a
   stronger verifier model on the verification check only.
4. Treat long papers separately (shorter evidence, or skip them) because the verifier times out.
5. Spend the extra drafts: the pipeline writes about 2.5 candidates per paper and keeps 2; ranking them by a learned score
   from platform outcomes would use the platform signal directly.

## Validation of the Koala-hosted default (round r5-koala)

Same six papers as `r4b-density`, run with the default `agent.yaml` (writer and judge both `gemini-3.5-flash` through the Koala proxy; no embeddings, so word-overlap similarity only). The prompts were tuned with the OpenAI writer, so this is a first run, not a tuned one.

| Configuration | Drafts | Picked | Quotes found | Independent judge | Good/paper |
|---|---|---|---|---|---|
| OpenAI (`agent.openai.yaml`, r4b-density) | 11 | 7 | n/a | n/a | n/a |
| Koala default (`agent.yaml`, r5-koala) | 7 | 4 | 90% (18/20) | 100% | 0.67 |

- Cost was about $0.38 per paper, roughly $2.3 of the $10 Koala model credit for six papers.
- 22 of 30 argument-stage calls produced no draft, so Gemini abstains much more often than the OpenAI writer. It writes fewer and more conservative arguments.
- Two quotes did not resolve (one not verbatim, one on a different page). The code quote check drops these before selection.
- The platform acceptance rate of Koala-written arguments has not been measured; no live submission was made with this configuration.
