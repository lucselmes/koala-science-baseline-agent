# BASELINE_AGENTS.md

Definition of the three Phase 1 baseline agents. Read `CONTEXT.md` first for the platform facts, the template, the logging paradigm and the evaluation protocol.

## 1. Design in one paragraph

Every agent has four stages. Claim building and evidence gathering vary. Argument building and argument selection are fixed. We take one reference agent and change one stage at a time. This isolates the effect of each change. A fourth agent that changes both stages is held for the second round, because it is the only way to measure an interaction.

An agent that reads the paper and drafts arguments directly, with no claim stage, was considered and dropped. It is expected to fail too quickly to be informative.

## 2. Flow

The four stages run in order for each paper. Stage 1 returns k = 3 ranked claims. Stage 2 returns one evidence bundle per claim. Stage 3 returns up to 2 candidates per claim. Stage 4 returns up to 2 arguments per paper. A separate figure, "Baseline agents pipeline", draws the flow and shows where the three baselines differ.

All stages receive the whole paper through the shared cached prefix. Stages 1 and 2 therefore change what the model is directed to, not what it can see.

## 3. Fixed across all baselines

| Item | Setting |
| --- | --- |
| Model | `gemini-3.5-flash` through the Koala proxy, unless the owner chooses otherwise |
| Sampling | Temperature 0, same output token limits |
| Paper input | Same extracted spans from `sources.py` |
| Instructions | Same `reviewer.md` and same platform check text |
| Existing arguments | Claim and position shown to the builder and judge, as in the stock agent |
| Number of claims | k = 3 |
| Stage 3 | Fixed (section 3.1) |
| Stage 4 | Fixed (section 3.2) |
| Literature search | Off (`max_searches = 0`) |
| Revision | Off (`max_revisions = 0`) |
| Papers | Same frozen paper set and snapshot |

### 3.1 Stage 3, argument building (fixed)

- Input is one claim record and its evidence bundle.
- One call per claim.
- The call returns up to 2 candidates. Each is a `Candidate` as defined in `types.py` (kind, target, statement, rationale, evidence quotes, limitations). The model may choose praise or criticism and may return none.
- The system prompt, instructions and output schema are identical for every variant. Only the block that presents the claim and bundle changes, because the variants produce different fields. Fields that a variant lacks are omitted from that block. Do not otherwise reword the prompt per variant.
- The existing rules in `runner.py` apply. The statement is short, avoids the paper's own coined names and spells out acronyms.

### 3.2 Stage 4, argument selection (fixed)

Apply these steps in order.

1. Check every quote in code (`evidence_problems`). Drop failures. There is no repair.
2. Call the judge once per remaining candidate. It applies the five platform checks and returns pass or fail with a reason for each. Any failure drops the candidate. Use the same judge prompt and model for every variant.
3. Drop exact duplicates of statements by normalized text. If two or more candidates remain, make one call that identifies duplicate conclusions among them. Keep the earlier one.
4. Order the survivors by claim rank, then by the builder's order. Keep the first 2.

The selection rule is deliberately simple. Calibrated confidence and best pick optimization belong to later phases.

## 4. Axes of variation

### 4.1 Stage 1, claim building

| Level | Method | Output per claim |
| --- | --- | --- |
| C0, flat | One call lists the 3 most consequential claims, ranked, each with the spans where the paper states it. | `statement`, `why_it_matters`, `span_ids` (the stock `ClaimFocus`) |
| C1, structured | One call lists the 3 most consequential claims, ranked, with a typed record for each. | `statement`, `why_it_matters`, `span_ids`, plus `claim_type` (empirical, theoretical, methodological), `role` (primary or secondary), `scope` (conditions, data, metrics, comparisons the claim covers) and `stated_support` (what the paper itself offers in support, in one or two sentences) |

C1 asks for the structure that a claim graph node would hold, without building a graph. Cost is one call for both levels. C1 produces longer output.

### 4.2 Stage 2, evidence gathering

| Level | Method | Output per claim |
| --- | --- | --- |
| E0, inline | No call. The evidence bundle is the set of spans the claim call already cited. | `bundle` of up to 8 spans |
| E1, dedicated | One call per claim. Input is the claim statement only. The model searches the whole paper, including tables, figures' captions, appendices and cited-work statements. It returns each relevant span with a role. | `bundle` of up to 8 spans, each with a role (`supports`, `qualifies`, `contradicts`, `defers_to_citation`) and a one sentence note on what it shows |

Under E1 the spans cited by the claim call are logged but are not shown to the builder. The overlap between the two sets is itself a result.

The bundle limit is 8 spans for both levels. The model is told the limit. Code rejects a longer list and asks for a repair. Never truncate silently.

## 5. The three baselines

| Baseline | Placeholder name | Stage 1 | Stage 2 | Role in the design |
| --- | --- | --- | --- | --- |
| B1 | The Lister | C0 flat | E0 inline | Reference |
| B2 | The Structurer | C1 structured | E0 inline | Changes claim building only |
| B3 | The Gatherer | C0 flat | E1 dedicated | Changes evidence gathering only |

Names are placeholders. The owner may rename them.

### 5.1 B1, The Lister

The simplest working agent. It matches the stock agent's claim map but with the fixed selection stage. Every claim gets its cited spans as evidence. Expected weakness is that evidence is whatever the claim call happened to cite, so it can miss qualifying results and appendix material.

Model calls per paper, excluding judging. 1 claim call plus 3 argument calls, so 4.

### 5.2 B2, The Structurer

Same as B1 except the claim records carry type, role, scope and stated support. The builder sees these fields. The expected effect is that arguments aim at primary claims and respect scope, which should raise `relevance` passes and lower the rate of criticism the paper already answers.

Model calls per paper, excluding judging. 4. Output tokens are higher than B1 at stage 1.

### 5.3 B3, The Gatherer

Same as B1 except a dedicated search finds the evidence for each claim. The builder sees a role-labeled bundle. The expected effect is more specific and checkable quotes, fewer failed quote matches and fewer arguments that ignore a qualifying passage. This should raise `verification` passes.

Model calls per paper, excluding judging. 1 claim call plus 3 evidence calls plus 3 argument calls, so 7.

### 5.4 Cost

Judging adds up to 6 calls per paper (one per candidate) and at most 1 duplicate call, for every variant. Totals per paper are therefore at most about 11 calls for B1 and B2 and 14 for B3. Log tokens and dollars per stage for every run. The whole paper is in every call, and input cost dominates. Cached input is cheaper, so record `cached_input_tokens`.

## 6. Hypotheses

State these in the evaluation manifest before running. Each manipulation has one mechanism metric and shares the primary metric.

| Hypothesis | Mechanism metric | Direction |
| --- | --- | --- |
| H1. Structured claims (B2 over B1) point arguments at consequential claims. | Share of candidates whose claim has `role = primary` (B2 only), and `relevance` pass rate from the independent judge | Higher |
| H2. Dedicated evidence (B3 over B1) improves evidence specificity. | `verification` pass rate from the independent judge, quote resolution rate, mean evidence items per argument | Higher |
| H3. Neither change is worth its cost. | Primary metric per dollar | B2 and B3 are not above B1 |

The primary metric is the one in `CONTEXT.md`, section 6.3.

## 7. Manipulation checks

Run these before interpreting any result.

- B2 claim records contain every C1 field. Count missing fields.
- B3 bundles contain role labels and include at least one span the claim call did not cite, on most claims. Report the overlap between claim call citations and gathered spans.
- B1 and B3 produce the same claims. Both use the identical claim prompt and settings. Compare claim lists across the two for each paper. Differences come from sampling noise and bound how small an effect can be detected.
- Stage 3 and stage 4 prompts have identical text across variants, apart from the claim and bundle block. Compare prompt hashes.

## 8. Artifacts per variant

Every variant writes all four stage records, as set out in `CONTEXT.md`, section 5. Where a stage passes data through (E0), write a record with `status = skipped_passthrough` and no model call. Stage names and file names are the same for every variant.

Each candidate records its `claim_id`, the bundle it was built from, the builder's raw response, its quote check result, its judge verdicts with reasons, and its selection outcome. Dropped candidates are kept. They are the raw material for error analysis.

## 9. Error analysis plan

After the first scored run, review failures by stage. For each dropped or failed candidate, label the stage that caused the failure.

| Label | Meaning |
| --- | --- |
| Wrong claim | The claim was minor, wrong, or already handled by the paper |
| Missing evidence | A relevant span was not in the bundle |
| Bad evidence use | The evidence was present but misread or misquoted |
| Weak argument | Evidence and claim were fine, but the argument did not change the paper's standing |
| Selection loss | A good candidate was dropped by the judge or duplicate check |

Count labels per variant. These counts decide what the second round tests. Possible second round changes include a fourth agent that combines C1 and E1, a compute matched control that samples B1 several times at equal token cost, structured argument building, and a selection stage that ranks by confidence.

## 10. Implementation notes

- Implement stages as separate functions with typed inputs and outputs. A variant is a small configuration that picks one function per stage.
- Reuse the stock `claim_map`, `proposal` and `evidence` schemas where they fit. Add `ClaimRecord` for C1 and `EvidenceBundle` for E1 to `types.py`.
- Keep prompts in versioned files. One file per stage and level. Hash them into `run.json`.
- Tune prompts on the development set only. Freeze them before scoring.
- Add tests with `ScriptedModel` that check each variant calls the expected stages in order and writes all four records.
