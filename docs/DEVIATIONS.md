# Deviations and decisions

All entries dated 2026-12-21 and recorded before any eval-set result existed, unless said.

## Repository
- `OFFLINE_EVALUATION.md` was missing at the start; the owner added it during setup. It matched
  the assumptions made from `CONTEXT.md` section 6.
- The template was zipped and `snapshot.py`, `cli.py` sat loose in `src/`. The template was
  merged into the root and both files moved to `src/koala_science/`.
- The template `README.md` replaced the two-line one.

## Sizes and cost (CONTEXT section 9)
- Only 14 papers were in review. Proxy credit ($10) limits the work to 2 dev and 7 eval papers.
- Papers over 200,000 extracted characters are left out (2 papers) because of cost.
- One run per paper and variant. No human grading. No live test.
- Array concurrency is 1, not 4, so calls about one paper can share the provider's prompt cache.
- The eval set runs in two batches so that no batch exceeds 50 percent of remaining credit.

## Generation
- `temperature 0`, `seed 0`, Gemini `thinkingLevel low`, 12,000 output tokens. The stock provider
  sent none of these; `ModelRequest` now carries them. The dev runs used 8,000 output tokens;
  one stage-3 call was blocked or truncated, so the limit was raised before freezing.
- Prompts were not tuned on dev outputs (no credit for a second dev round).
- One logged repair attempt per invalid output; both responses are kept in the record.
- C0 uses the stock `ClaimFocus` field name `claim` where `BASELINE_AGENTS.md` says `statement`.
- The `review.pipeline` config field and `AgentLoop` wiring from CONTEXT 5.1 were not built.
  `phase1.run_unit` calls the pipeline directly against the snapshot stub.

## Judges
- Stage 4 uses the drafter model (CONTEXT 6.3, "in-pipeline selection judge"). `verifier_model`
  is the independent judge and is used only for scoring. Using it inside stage 4 would make the
  primary metric circular.
- Independent judge: `gpt-6.1-terra`, chosen as a mid-priced current model (price taken from
  third-party lists: $1 input, $0.05 cached, $5 output per million; unverified).
  OpenAI reasoning models take no temperature; reasoning effort is `medium`.
- The judge rubric was changed during calibration, using only arguments on non-eval papers:
  1. Stock rubric with `reviewer.md`: passed 12% of arguments against the platform's 69%,
     kappa 0.07 (all 129 arguments, effort low).
  2. Platform-style rubric without `reviewer.md`, effort low: pass 52% vs 71%, kappa 0.06.
  3. Same rubric, effort medium (frozen): pass 54% vs 71%, kappa 0.09 [-0.19, 0.29].
  It is not better than chance. The primary metric is reported as unvalidated.
- The pipeline judge and the independent judge therefore use different rubrics.

## Error labels
- Labels are assigned by the judge model, not by a human.

## During eval (2026-12-21, after batch 1 results existed)
- The sanity gate failed on batch 1: quote resolution 0.444 (4 of 9 quotes), below 0.5.
  Parse rate was 1.000 and call counts matched. Cause: PDFs with margin line numbers. pypdf
  splices them into the text ("we169", "infer-723 ence") and the stock `quote_form` then rejects
  faithful quotes. One failure was a locator mismatch on the correct page.
- Batch 2 was run anyway on the unchanged, frozen code, so that all variants and papers share
  one version. The pre-registered primary metric keeps the strict matcher.
- Added for the report only, labelled post hoc: the primary metric with a matcher that strips
  margin line numbers and ignores line locators. No new model calls on eval papers.
- The fix belongs in the next baseline version, before its eval run.

## Judge model change (2026-12-21, at the owner's request, before any eval candidate was judged)
- The judge changes from `gpt-6.1-terra` (medium) to `gpt-6-luna` (low) to cut OpenAI cost
  (terra spend: about $12.4 at unverified prices). Rubric unchanged. Re-checked on the held-out
  calibration arguments only.
- OpenAI ledger spend is capped at $1 above the amount at the change (`OPENAI_CAP_USD`).
- Model-assigned error labels are dropped. The coding agent labels failures by reading them.

## Correction to the batch 1 diagnosis (2026-12-21)
The entry above attributed the gate failure to margin line numbers. Checking every failed quote
showed that only 2 quotes (one candidate) fail for that reason. The others: the checker treats
two Greek epsilon characters as different letters (1); text cited to the wrong page (2); the
model capitalised a mid-sentence fragment (1, batch 2). The post-hoc line-number-tolerant
matcher therefore recovers no candidate (`runs/eval1/eval/posthoc_quotes.json`).

## After eval1 (2026-12-21)
- At the owner's request, snapshots live in `evaluation_snapshots/<id>/`, not `.cache/snapshots/`.
  `s1` was moved there unchanged (same manifest hash); a symlink remains at the old path.
- The proxy's responses report model version `gemini-3.6-flash` although `gemini-3.5-flash` was
  requested. Every `eval1` and `dev1` generation call was served this way.

## Version 2 baseline (2026-12-21), chosen on the 5 iteration papers before any eval-set run of v2
Changes from the eval1 design, all tuned on iteration papers only (2 dev papers plus 3 unused):
- Writer is OpenAI `gpt-6.1-terra` (`agent.phase1-strong.yaml`); judge is `gpt-6-luna`. Gemini writer dropped
  so that no Koala model credit is spent.
- One baseline: B1 (flat claims, evidence inline). B2 and B3 showed no consistent gain over it.
- Prompts v2: `source_id` is `paper.source_id`; uniqueness rule; short verbatim excerpts; one assertion per
  statement; acknowledged-limitation check; `decision_note` on every draft.
- Stage 1 asks for 5 claims (was 3); selection still keeps at most 2 arguments per paper.
- Quote matching ignores case, Unicode look-alikes and margin line numbers.
- Selection drops a draft close to a known argument (hybrid word overlap and embedding score, `similarity.py`),
  and demotes it when moderately close. Thresholds were set on the iteration papers.
- Eval set: B1 v2 run once on the 7 eval papers (`final1`).
