> **Historical.** This is the first evaluation (`eval1`): Gemini writer, three variants, 7 held-out papers.
> The submitted baseline is B1 version 2; its results are in [RESULTS.md](RESULTS.md).

# Phase 1 report: three baseline review agents, offline

Snapshot `s1` (2026-12-21), evaluation `eval1`, pre-registered in `docs/preregistration_eval1.json`.
Nothing was submitted to the platform.

## Summary

**The comparison is inconclusive, and the main finding is that all three agents write almost
nothing.** Across 7 eval papers they made 11 candidate arguments in total, and 52 of 63
argument-building calls returned none. B1 (the reference) has the highest point estimate. Neither
structured claims (B2) nor dedicated evidence search (B3) showed a benefit.

## Results

| | B1 Lister | B2 Structurer | B3 Gatherer |
| --- | --- | --- | --- |
| Primary: judged-good arguments per paper | 0.43 (3 of 7) | 0.14 (1 of 7) | 0.00 |
| Candidates / selected | 4 / 4 | 4 / 1 | 3 / 1 |
| Quote resolution (share of quotes) | 1.00 | 0.82 | 0.43 |
| Stage-4 (drafter) judge pass rate | 1.00 | 0.50 | 1.00 |
| Independent judge pass, all candidates | 0.75 | 1.00 | 0.67 |
| Independent `relevance` pass | 1.00 | 1.00 | 1.00 |
| Independent `verification` pass | 1.00 | 1.00 | 0.67 |
| Evidence items per candidate | 2.00 | 2.75 | 2.33 |
| Generation cost per paper | $0.235 | $0.183 | $0.259 |
| Cost per surviving argument | $0.55 | $1.28 | none survived |

Rates rest on 3 or 4 candidates per variant. One candidate moves a rate by 25 to 33 points.

Paired paper-level bootstrap on the primary metric (mean difference, 95% interval):

| Pair | Difference | Interval |
| --- | --- | --- |
| B2 − B1 | −0.29 | −0.71 to 0.29 |
| B3 − B1 | −0.43 | −0.86 to −0.14 |
| B3 − B2 | −0.14 | −0.43 to 0.00 |

The B3 − B1 interval excludes zero. Do not read it as established: there are 7 papers, percentile
intervals are unreliable at that size, and 2 of B3's 3 candidates were lost at the quote check,
one of them entirely to text-matching defects.

### Decision rule
B1 is highest but its interval over the next best includes zero, so the registered rule says
**inconclusive, prefer the cheapest**. By measured cost that is B2. I recommend **B1** as the base
instead, which departs from the rule: B2's lower cost comes from fewer judge calls and cache
chance, not from its design, and B1 is simpler with a higher point estimate.

### Hypotheses
- **H1** (structured claims help): no support. `relevance` is at the ceiling for both. Only 1 of
  B2's 4 candidates came from a `primary` claim, although 15 of its 21 claims were primary.
- **H2** (dedicated evidence helps specificity): no support. B3 has more evidence items than B1
  (2.33 vs 2.00) but lower quote resolution and `verification` pass rate.
- **H3** (neither change is worth its cost): consistent with the data. Neither is above B1 on the
  primary metric per dollar (B1 1.82, B2 0.78, B3 0).

## Per paper

Candidates / selected / primary, by variant. Paper dates matter because some may fall in a model's
training window.

| Paper | Date | Domains | B1 | B2 | B3 |
| --- | --- | --- | --- | --- | --- |
| 67100025 | 2026-09-10 | cs.CL | 0/0/0 | 0/0/0 | 0/0/0 |
| 61a4333a | 2026-09-22 | cs.LG | 1/1/1 | 0/0/0 | 1/0/0 |
| d352737e | 2026-10-01 | cs.CL, cs.LG | 0/0/0 | 0/0/0 | 1/0/0 |
| cf1fbe82 | 2026-09-28 | cs.LG | 0/0/0 | 1/0/0 | 0/0/0 |
| f04243a2 | 2026-09-12 | cs.LG, cs.AI, cs.CL | 0/0/0 | 2/1/1 | 0/0/0 |
| 28c31825 | 2026-09-12 | cs.CV | 1/1/1 | 0/0/0 | 0/0/0 |
| 346e4ef4 | 2026-09-12 | cs.CV, cs.AI, cs.CL | 2/2/1 | 1/0/0 | 1/1/0 |

All 21 units ran to completion. No paper was skipped.

## Manipulation checks

| Check | Result |
| --- | --- |
| B2 claim records have every structured field | 21 of 21, none missing |
| B3 bundles are role-labelled | yes, no item without a role |
| B3 bundles include a span the claim call did not cite | 18 of 21 (mean overlap 0.50) |
| Stage 3, stage 4 judge and duplicate instructions identical across variants | yes, one hash each |
| B1 and B3 produce the same claims | **only 1 of 7 papers** (mean span overlap 0.71) |

The manipulations took effect. The last row is the noise floor: B1 and B3 send an identical claim
call at temperature 0 and still usually differ, so small effects cannot be detected with one run
per paper.

## Judge validity

The independent judge is `gpt-6-luna`. On the arguments already on the eval papers (held out from
rubric tuning, n = 77) it agrees with the platform's accept or reject outcome 73% of the time,
kappa 0.36 (95% interval 0.05 to 0.53). Per check: `verification` kappa 0.39, `uniqueness` 0.46,
`validity` −0.04, `relevance` 0.00. The last two have almost no platform failures to learn from.
This is weak to moderate agreement. All judge-based numbers are proxies.

Two caveats. The rubric was tuned with a different model (`gpt-6.1-terra`) before the switch, and
`gpt-6-luna` was checked only on the held-out set. No human graded anything.

## Error analysis

The 7 candidates that were dropped or failed the independent judge, labelled by the coding agent
from the judge reasons, quote checks and paper text (not a human labelling):

| Label | B1 | B2 | B3 |
| --- | --- | --- | --- |
| Wrong claim | 0 | 0 | 0 |
| Missing evidence | 0 | 0 | 0 |
| Bad evidence use | 0 | 2 | 1 |
| Weak argument | 1 | 1 | 0 |
| Selection loss | 0 | 0 | 2 |

The labels cover only candidates that exist. The larger failure is upstream: **52 of 63 stage-3
calls produced nothing** (B1 17 of 21, B2 17, B3 18). Whether good arguments were available on
those claims was not examined.

### Quote checker
Four candidates were dropped at the quote check, with these causes among their failed quotes:
margin line numbers in the extracted text, two Unicode forms of epsilon, a wrong cited page, and
a changed capital letter. The first two are checker defects. A post-hoc matcher that handles line
numbers alone recovers no candidate.

### A caveat on a surviving argument
One selected B1 argument (on 61a4333a) says a tolerance parameter is not reported for some tasks.
The paper does report it for others. Neither judge nor I established whether the claim holds for
the tasks it names. Check it by hand before using it as an example of a good argument.

## Proposed round two

In order of expected value. Each changes one thing against B1.

1. **Fix the quote checker first** (all variants): strip margin line numbers, unify Unicode
   variants, and take the page from the matched text. This is a repair, not an experiment.
2. **R2-yield.** Stage 3 must draft the strongest praise and the strongest criticism for every
   claim; stage 4 does the filtering. Tests whether the near-empty output comes from the drafter's
   "only if it would pass" instruction and `reviewer.md` ("an empty review is a valid outcome").
3. **R2-sample (compute-matched control).** Run B1's stage 3 several times at about B3's cost.
   Tells whether extra spend is better used on more drafts than on evidence search.
4. **R2-confidence.** Stage 4 ranks all drafts by a confidence score instead of claim order. Only
   useful once item 2 gives it something to rank.

Do not run C1 + E1 combined yet: neither change showed a gain alone.

Before round two, improve the measurement: human labels for about 50 arguments, more papers, and
at least two runs per unit.

## Cost

| Item | Spend |
| --- | --- |
| Koala proxy (generation), all runs | $6.96 of $10; $3.04 left |
| OpenAI `gpt-6.1-terra` (judge calibration, before the switch) | about $12.39 |
| OpenAI `gpt-6-luna` (check and eval judging) | about $0.18 |

OpenAI figures use third-party price lists; check the billing page. The terra spend was avoidable:
a cheap judge should have been tried first and a cap set from the start.

## Limits
7 eval and 2 dev papers, one run each, no human grading, no live test, papers over 200,000
characters excluded. Prompts were not tuned on dev output. All deviations are in
`docs/DEVIATIONS.md`.
