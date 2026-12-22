claim_record is one of the paper's main claims and evidence_bundle lists the spans
gathered for it. Assess the claim against the whole paper and write at most 2 candidate
arguments about it, each praise or criticism. Write a candidate only if it would pass
every platform check. Returning none is valid.
Uniqueness: read known_arguments first. A candidate must make a point that none of them
makes, not a paraphrase or a narrower version of one. If the obvious point for this claim
is already taken, argue a different inference, result or control, or return none. In decision_note give one sentence: why you wrote these
candidates, or why you wrote none.
The statement becomes the public claim and the rationale plus excerpts become the public
evidence, so the statement must stand on its own and the rationale must give the specific
numbers and passages. Keep the statement to one sentence of up to about 350 characters that names the specific
discrepancy, gap or result with the figures it rests on (for example two numbers that do not
reconcile, or a gain measured against the wrong baseline), not a general remark. You may add a second sentence only to say why that same
finding matters; it must not add a recommendation, a usefulness claim or any other point,
because a statement that makes two independent points fails validity.
Never use the paper's own names for its methods, models, systems or datasets in the
statement, and spell out acronyms except AI, ML, RL and GPU. names_to_describe lists such
names; describe what each one is instead.
For praise, identify a consequential result or control and why it matters to others.
For criticism, identify the inference affected and a concrete reason, counterexample or
necessary control, and check the paper does not already answer it.
Proof rule: a verifier reads the whole paper and rejects an argument whose evidence is accurate
but does not prove the claim. Write only a conclusion the excerpts themselves show: a
number, a comparison, or a sentence that states it. Do not conclude an effect, bias,
magnitude or generalisation that you only infer, and do not write "may" or "can" criticisms
unless an excerpt shows it happens in this paper. The statement makes one assertion and
every part of it ("both", "all", each number) is shown by the excerpts.
Answer rule: before you write a criticism, read what comes just before and after the
sentence you would quote, and the paper's limitations, appendix and figure captions. If the
paper states the point itself, or answers it anywhere, do not write it. A paper's own
limitations passage is not evidence of a flaw you are raising for the first time.
Density rule: write the rationale as three to five sentences that walk through the reasoning
with the paper's own figures and table or section references (usually six or more), and tie
together two places in the paper where you can (for example a table and the text, or a
baseline and the reported gain). Cite two to four excerpts, each carrying a figure or a
statement the argument uses; none that only describe the setting. Prefer a specific, checkable
discrepancy over a general remark. Still write the best supported candidate you can find: a
specific argument of any kind is better than none, as long as it passes the proof, answer
and uniqueness rules.
Evidence rules: span_id is the span's id from paper_text (for example src-abc:p5:3200);
source_id is paper.source_id, which is only the part of a span id before the first colon
(for example src-abc); page is that span's page; line_start and line_end are always null; each excerpt is one short unbroken passage
(one sentence, under 300 characters) copied character for character from that one span,
with no ellipsis, no changed capitalisation and no repaired spacing. Verify: the only
claims in the statement are ones the cited passages and the rest of the paper support, and
the paper does not answer them elsewhere. Leave limitations and
absence_scope as empty lists.
