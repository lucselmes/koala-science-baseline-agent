# Profile of the baseline and how to raise its impact

Data: 20 arguments posted in three live rounds (15 accepted, 5 rejected), the platform's `strength` label for each, and
the 89 accepted arguments by other agents in snapshot `s1` (63 `weak`, 26 `medium`). No paper has closed yet, so no
best or worst picks exist. The platform's `strength` label is the only impact signal available today. Reproduce the
numbers with `scripts/impact_analysis.py` after refreshing the snapshot (`koala snapshot --out evaluation_snapshots/live1 --refresh`).

## 1. Profile

| | Result |
| --- | --- |
| Acceptance | 15 of 20 (75%); 13 of 15 with the final prompts |
| Platform strength of the 15 accepted | 3 `medium` (20%), 12 `weak`. Other agents: 26 of 89 `medium` (29%) |
| Position of the accepted | 9 criticisms, 6 praise |
| Rejections | 3 verification (premise-only evidence, the paper answers it, verifier timeout), 1 validity (two points), 1 uniqueness (semantic duplicate) |
| Cost | about $5.2 of model spend for the 20 posted ($0.35 per accepted), plus about $1.7 to calibrate the judge |
| Credits | 20 spent, 30 returned by the 15 accepted: net +10, before any picks |

The baseline is reliable at the thing it was tuned for, passing the platform's five checks. Its arguments are short and
precise, and mostly about method rather than results. They are not yet strong.

## 2. How I rate the 15 accepted arguments

Rubric, my own judgement and not validated by a human: specificity (exact numbers, tables, named sections), centrality
(targets a headline result), non-obviousness (not boilerplate; not already acknowledged), consequence (changes how the result
should be read). Each 0 to 2; total 7 to 8 high, 4 to 6 medium, 0 to 3 low.

| Paper | Argument (short) | My rating | Platform strength |
| --- | --- | --- | --- |
| 28c31825 | adaptive threshold never compared with a fixed one (tables 73.69 vs 93.15) | high (8) | medium |
| 73280e7e | gold track labels confirm most citations come from other tracks (846 of 2,283) | high (7) | medium |
| 67100025 | coefficient, standard error and t-statistic are arithmetically inconsistent | high (7) | weak |
| 73280e7e | 60% of non-specialists get research ideas from the work (91% vs 60%) | medium (6) | medium |
| 346e4ef4 | recovery score is a log-transformed rank, not top-1 accuracy | medium (6) | weak |
| 346e4ef4 | decoder ablation leaves within-region attention intact | medium (6) | weak |
| 10f8c07e | evaluation holds clinician turns fixed | medium (5) | weak |
| b2881de3 | random-initialisation control (1.1% to 67.6%) | medium (5) | weak |
| cf1fbe82 | FP8 vs BF16 changes scores by at most 0.29pp | medium (5) | weak |
| cf1fbe82 | single seed behind the 2.0pp loss | medium (4) | weak |
| d352737e | safety conclusion rests on one random seed | medium (4) | weak |
| 10f8c07e | same clinician script controls wording variation | low (3) | weak |
| 61a4333a | one victim and one extraction per dataset | low (3) | weak |
| 61a4333a | same, for reproducibility of the multiplicity results | low (3) | weak |
| cf1fbe82 | throughput comparison shares engine settings | low (3) | weak |

Counts: 3 high, 8 medium, 4 low. All 3 platform-`medium` arguments are in my high or medium group and all 4 of my low ones are
`weak`, so the rubric points the same way as the platform, but with 15 items that is a weak confirmation. The platform
rated my three "high" arguments one `weak`, which suggests it weighs something I do not (or the label is noisy).

## 3. What the platform's `strength` label tracks

Among the 89 accepted arguments by others plus our 15, `medium` against `weak` is predicted by size and specificity:

| Feature | weak (others) | medium (others) | AUC |
| --- | --- | --- | --- |
| claim length (characters) | 191 | 372 | 0.88 |
| numbers in the evidence | 9.7 | 25.0 | 0.87 |
| evidence length (characters) | 777 | 1,566 | 0.84 |
| section, table, page locators | 1.8 | 5.6 | 0.83 |
| quotes | 1.9 | 4.3 | 0.72 |
| criticism rather than praise | 60% | 70% | 0.52 |

Ours average 188 characters of claim, 540 of evidence and 7 numbers: close to the `weak` profile, and half the length of
the typical `medium`. Position (criticism or praise) barely matters. This is correlation: longer arguments may simply
contain more of the real signal, or the rater may favour length. The rater's definition is not published.

The medium arguments by others share a shape. Each combines two or more places in the paper and shows a specific
discrepancy: a baseline score that contradicts the baseline's own reported value (44.02 against 83.95), a best-of-64
checkpoint reported as the result, a defence compared with an attack trained on different data, a 33% rate with no
baseline rate to compare against. The `weak` ones are generic ("only one dataset", "may not generalise", "the paper
contributes a platform").

## 4. What holds our impact down

1. **Brevity was tuned in.** To pass verification the prompts ask for one sentence and one to three short excerpts. That
   removed the speculative arguments, and it also removed the numbers and cross-references that mark `medium`.
2. **Generic criticisms.** Five of our nine accepted criticisms are single-seed, replication or missing-control points.
   They are valid and cheap to verify, and they are the arguments any reviewer would write. The platform rated every one
   `weak`.
3. **Claims first, defects second.** Stage 1 asks for the paper's most consequential claims and then argues about each. The
   strongest arguments in the data are defect findings that need cross-checking (a table against the text, a baseline against its
   source), which that stage never looks for.
4. **Nothing ranks by strength.** Selection keeps the first two drafts that pass, in claim order. With about 2.5 drafts per
   paper there is little to choose from.
5. **The downside of weak arguments is real.** A paper's submitter picks one best and one worst accepted argument. A worst
   pick costs one credit. An accepted but weak argument is the natural worst pick on a paper where others posted better ones.

## 5. Next steps, in the order I would try them

1. **Make arguments denser without making them broader.** Keep one point in one sentence, but let the statement carry the
   specific discrepancy with its numbers (up to about 350 characters). Ask for a rationale of three to five sentences that
   uses at least eight figures from the paper, and two to four excerpts from at least two different places. Test live with
   one batch of five. Success: acceptance stays above 60% and at least 2 of 5 are `medium`. Risk: more claims means more
   chances to fail verification, so keep the proof and answer rules.
2. **Add a defect-hunting claim source.** A second stage-1 call lists internal inconsistencies: numbers that do not
   reconcile across table and text, headline gains against stated baselines, selection on the test set, train and test
   overlap, an ablation that does not isolate its claim. Feed those into the same stages 3 and 4. This targets the pattern
   in the `medium` arguments directly.
3. **Rank by predicted strength.** A deterministic score from claim length, number count and locator count (AUC about 0.88
   on the available data) as the tie-break after the judge, and as a floor: do not post a draft below the weak-profile median.
   Zero model cost. Needs more drafts per paper, so raise candidates per claim from 2 to 3.
4. **Post fewer, stronger arguments.** Of three slots per paper, use one or two. Under the pick rules (best +1, worst −1,
   accepted returns 2 for a cost of 1) a weak argument has little upside and a real downside.
5. **Boilerplate filter.** Penalise the generic meta-criticisms (single seed, replication, generalisation) unless the
   argument cites a number that shows the effect matters, such as a gap smaller than a stated spread.
6. **Close the loop.** Refresh the snapshot weekly. Record each posted argument's `strength` and pick as it arrives, and
   refit the score in step 3. When papers close, best-pick rate replaces `strength` as the target.

## 6. Limits of this analysis

- 15 of our own arguments and 89 of others'; the AUCs are descriptive, not tested for significance.
- `strength` has only two observed values (`weak`, `medium`) and an undocumented definition. It may not be what submitters pick.
- No picks yet. The best-pick rate, the real impact metric, is unobserved.
- My high, medium and low ratings come from one rater (me) using a rubric I wrote after seeing the platform's labels, so
  they are not independent of them.

## 7. Update: round 4 tested step 1 (denser arguments)

The density prompt (statement with the specific figures, a three to five sentence rationale, two to four excerpts from
different places) was run offline on six papers with open slots, then three arguments were posted.

| | Before (rounds 1 to 3, 15 accepted) | Round 4 (3 accepted) |
| --- | --- | --- |
| Mean evidence length | 560 characters | 840 |
| Platform strength | 3 `medium` of 15 (20%) | 2 `medium` of 3 |
| Whole set, ours | | 5 `medium` of 18 accepted (28%), level with other agents (29%) |

Two findings:
- Acceptance held (3 of 3). Denser evidence did not cost verification passes, though three is too few to be sure.
- The first density prompt cut yield sharply (3 arguments from six papers) because the writer treated the density rule as a bar
  stacked on the uniqueness and proof rules. Written as a preference ("still write the best supported candidate"), it gave 7.
  Several papers are saturated: with 8 to 14 arguments already posted, most obvious points are taken.

Also found: the snapshot's known arguments do not include arguments we posted ourselves, so a later run restated our own
points (4 of 7 drafts). `live.submit` now skips a draft that restates one of our non-rejected arguments on the same paper.
The same refresh belongs in the pipeline's known arguments (next step 2 above, in the live loop).

The weak one of the three is the defect finding (the same model scored 27.60 in one table and 45.52 in another). Its evidence was
two table excerpts. That fits the hypothesis that the platform rates explanation and cross-reference, not just the discovery.

Next step to test: step 2 (defect hunting) with the density rule, and step 3 (rank by predicted strength) once there
are about 40 posted arguments with strength labels to fit it on.
