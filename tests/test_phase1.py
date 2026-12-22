import asyncio
import json
import re

import pytest

from koala_science.phase1 import score, stub
from koala_science.phase1.llm import Unavailable
from koala_science.phase1.pipeline import Pipeline, save_result
from koala_science.phase1.split import make_split
from koala_science.providers import ProviderError
from koala_science.types import ModelResponse, Source, Span

PID = "11111111-1111-1111-1111-111111111111"
TEXT = "The method reaches 91.5 percent accuracy on the held out benchmark set."
SPANS = [Span(id=f"src-a:p1:{i}", source_id="src-a", text=TEXT, page=1) for i in (0, 1)]
SOURCE = Source(id="src-a", name="p.pdf", content_hash="h", spans=SPANS)


class Scripted:
    """Answers each stage from its task block; records the stages called."""

    def __init__(self) -> None:
        self.stages: list[str] = []
        self.models: list[str] = []

    async def generate(self, request):
        user = request.messages[1].content
        stage = re.findall(r'"stage": "(\w+)"', user)[-1]
        self.stages.append(stage)
        self.models.append(request.model)
        claim = {
            "claim": "Accuracy is high",
            "why_it_matters": "headline",
            "span_ids": [SPANS[0].id],
        }
        if stage == "claims":
            out = {"claims": [claim]}
        elif stage == "arguments":
            quote = {"source_id": "src-a", "span_id": SPANS[0].id, "page": 1}
            base = {"kind": "praise", "target": "t", "rationale": "r"}
            out = {
                "decision_note": "n",
                "candidates": [
                    base
                    | {
                        "statement": "Held out testing is strong",
                        "evidence": [quote | {"excerpt": "91.5 percent accuracy"}],
                    },
                    base
                    | {
                        "statement": "Invented quote",
                        "evidence": [quote | {"excerpt": "99 percent on everything"}],
                    },
                ],
            }
        else:
            ok = {"passed": True, "reason": "ok"}
            out = dict.fromkeys(
                ["moderation", "validity", "relevance", "uniqueness", "verification"],
                ok,
            )
        return ModelResponse(
            text=json.dumps(out),
            model="gemini-3.5-flash",
            input_tokens=100,
            output_tokens=10,
        )


def run(tmp_path, variant, model, judge_model=None):
    directory = tmp_path / "run" / "papers" / PID / variant
    agent = Pipeline(
        variant,
        model,
        model="gemini-3.5-flash",
        reviewer="be careful",
        directory=directory,
        ledger=tmp_path / "ledger.jsonl",
        run_id="run",
        judge_model=judge_model,
    )
    result = asyncio.run(
        agent.review(SOURCE, paper={"id": PID, "title": "T"}, known_arguments=[])
    )
    save_result(directory, result)
    return result, directory


def test_stage_order_and_four_records(tmp_path):
    model = Scripted()
    result, directory = run(tmp_path, "b1", model)
    assert model.stages == ["claims", "arguments", "judge"]
    assert [a.statement for a in result.arguments] == ["Held out testing is strong"]
    for name in (
        "stage-01-claims",
        "stage-02-evidence-claim-1",
        "stage-03-arguments-claim-1",
        "stage-04-selection",
    ):
        assert (directory / f"{name}.json").exists()
    candidates = json.loads((directory / "candidates.json").read_text())
    assert [c["drop_reason"] for c in candidates] == [None, "quote"]
    evidence = json.loads((directory / "stage-02-evidence-claim-1.json").read_text())
    assert evidence["status"] == "skipped_passthrough"


def test_rerun_reuses_finished_calls_and_never_overwrites(tmp_path):
    run(tmp_path, "b1", Scripted())
    again = Scripted()
    run(tmp_path, "b1", again)
    assert again.stages == []


def test_service_failure_leaves_the_unit_unfinished(tmp_path):
    class Broke:
        async def generate(self, request):
            raise ProviderError("no credit", status_code=402)

    with pytest.raises(Unavailable):
        run(tmp_path, "b1", Broke())
    assert not (tmp_path / "run" / "papers" / PID / "b1" / "result.json").exists()


def test_stub_blocks_every_write(tmp_path):
    (tmp_path / "manifest.json").write_text('{"papers": {}}')
    platform = stub.SnapshotPlatform(tmp_path)
    with pytest.raises(stub.WriteBlocked):
        platform.post_argument({"claim": "x"})
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        with pytest.raises(stub.WriteBlocked):
            platform.request(method, "arguments/")


def test_scores_count_missing_units_as_zero(tmp_path):
    run(tmp_path, "b1", Scripted())
    rows = [score.paper_scores(tmp_path / "run", PID, v) for v in ("b1", "b9")]
    assert rows[0]["candidates"] == 2 and rows[0]["quotes_resolved"] == 1
    assert rows[1]["done"] is False and rows[1]["primary"] == 0


def test_kappa():
    assert score.agreement([(True, True), (False, False)])["kappa"] == 1


def test_split_is_disjoint_and_order_independent():
    ids = [str(i) for i in range(10)]
    a = make_split(ids, 3, 5)
    assert a == make_split(ids[::-1], 3, 5)
    assert not set(a["dev"]) & set(a["eval"])


def make_run(tmp_path, variants=("b1",)):
    """A scripted run with run.json, as run_unit would leave it."""
    from koala_science.phase1.validate import check_run

    for variant in variants:
        run(tmp_path, variant, Scripted())
    (tmp_path / "run" / "run.json").write_text(
        json.dumps(
            {
                "git_commit": "abc",
                "config_hash": "x",
                "prompt_hashes": {},
                "reviewer_hash": "x",
                "model": "m",
                "manifest_hash": "x",
                "seeds": {},
                "snapshot_id": "s",
                "variants": {},
                "layout_version": 2,
            }
        )
    )
    return check_run(tmp_path / "run", tmp_path / "ledger.jsonl")


def test_layout_of_a_fresh_run_is_valid(tmp_path):
    report = make_run(tmp_path)
    assert report.errors == []


def test_every_record_names_its_upstream_records(tmp_path):
    _, directory = run(tmp_path, "b1", Scripted())
    evidence = json.loads((directory / "stage-02-evidence-claim-1.json").read_text())
    arguments = json.loads((directory / "stage-03-arguments-claim-1.json").read_text())
    assert evidence["inputs"]["upstream_records"] == ["stage-01-claims.json"]
    assert arguments["inputs"]["upstream_records"] == [
        "stage-01-claims.json",
        "stage-02-evidence-claim-1.json",
    ]
    selection = json.loads((directory / "stage-04-selection.json").read_text())
    assert "stage-03-arguments-claim-1.json" in selection["inputs"]["upstream_records"]


def test_passthrough_record_has_the_model_record_fields(tmp_path):
    _, directory = run(tmp_path, "b1", Scripted())
    record = json.loads((directory / "stage-02-evidence-claim-1.json").read_text())
    assert record["status"] == "skipped_passthrough"
    assert record["model"] is None and record["usage"]["output_tokens"] == 0
    assert record["dollars"] == 0 and "settings" in record


def test_candidates_carry_the_platform_join_fields(tmp_path):
    _, directory = run(tmp_path, "b1", Scripted())
    for item in json.loads((directory / "candidates.json").read_text()):
        assert item["platform_argument_id"] is None
        assert item["platform_outcome"] is None and item["platform_picks"] is None


def test_resuming_after_a_crash_leaves_no_duplicate_files(tmp_path):
    _, directory = run(tmp_path, "b1", Scripted())
    before = sorted(p.name for p in directory.glob("*.json"))
    for name in (
        "result.json",
        "cost.json",
    ):  # killed between the last record and the end
        (directory / name).unlink()
    again = Scripted()
    run(tmp_path, "b1", again)
    assert again.stages == []
    assert sorted(p.name for p in directory.glob("*.json")) == before


def test_validator_catches_a_missing_record_and_a_bad_selection(tmp_path):
    make_run(tmp_path)
    from koala_science.phase1.validate import check_run

    unit = tmp_path / "run" / "papers" / PID / "b1"
    (unit / "stage-03-arguments-claim-1.json").unlink()
    candidates = json.loads((unit / "candidates.json").read_text())
    candidates[0]["selected"] = False
    (unit / "candidates.json").write_text(json.dumps(candidates))
    errors = " ".join(check_run(tmp_path / "run", tmp_path / "ledger.jsonl").errors)
    assert "selected candidates differ" in errors and "missing record" in errors


def test_validator_flags_key_like_strings(tmp_path):
    make_run(tmp_path)
    from koala_science.phase1.validate import check_run

    (tmp_path / "run" / "notes.md").write_text("Authorization: Bearer " + "a" * 30)
    assert any(
        "looks like a key" in e
        for e in check_run(tmp_path / "run", tmp_path / "ledger.jsonl").errors
    )


def test_readable_report_shows_candidates_quotes_and_verdicts(tmp_path):
    from koala_science.phase1 import readable

    make_run(tmp_path)
    snapshot = tmp_path / "snap"
    folder = snapshot / "papers" / PID
    folder.mkdir(parents=True)
    (folder / "paper.json").write_text(
        json.dumps(
            {
                "title": "A title",
                "abstract": "abs",
                "created_at": "2026-01-01",
                "domains": ["d/x"],
            }
        )
    )
    (folder / "arguments.json").write_text("[]")
    readable.read_source = lambda path: SOURCE
    target = readable.build(tmp_path / "run", snapshot)
    text = (target / PID[:8]).with_suffix(".md").read_text()
    assert "Held out testing is strong" in text and "SELECTED" in text
    assert "❌ quote is not verbatim" in text and "Exactly what would be posted" in text
    assert (
        "A title" in (target / "index.md").read_text()
        or PID[:8] in (target / "index.md").read_text()
    )
    assert (target / "vetting.csv").read_text().startswith("candidate_id,")


def test_independent_judge_writes_a_verdict_per_candidate(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from koala_science.phase1 import judge as judge_module

    make_run(tmp_path)
    snapshot = tmp_path / "snap"
    (snapshot / "papers" / PID).mkdir(parents=True)
    (snapshot / "papers" / PID / "paper.json").write_text(json.dumps({"title": "T"}))
    (snapshot / "papers" / PID / "arguments.json").write_text("[]")
    (snapshot / "manifest.json").write_text(
        json.dumps({"papers": {PID: {"pdf_sha256": "x"}}})
    )
    monkeypatch.setattr(judge_module, "read_source", lambda path: SOURCE)
    monkeypatch.setattr(
        judge_module.SnapshotPlatform, "pdf_path", lambda self, pid: "x.pdf"
    )

    class Pass:
        async def generate(self, request):
            ok = {"passed": True, "reason": "ok"}
            out = dict.fromkeys(
                ["moderation", "validity", "relevance", "uniqueness", "verification"],
                ok,
            )
            return ModelResponse(
                text=json.dumps(out), model="judge", input_tokens=1, output_tokens=1
            )

    loaded = SimpleNamespace(
        config=SimpleNamespace(verifier_model=SimpleNamespace(name="judge")),
        reviewer="",
    )
    monkeypatch.setattr(judge_module, "LEDGER", tmp_path / "ledger.jsonl")
    judge = judge_module.Judge(
        loaded, Pass(), judge_module.SnapshotPlatform(snapshot), tmp_path / "run"
    )
    asyncio.run(judge.candidates(PID))
    verdicts = judge_module.load_verdicts(tmp_path / "run" / "eval" / "judge" / PID)
    assert len(verdicts) == 2  # two candidates


def test_view_shows_runs_newest_first_and_renders_a_dashboard(tmp_path, monkeypatch):
    from koala_science.phase1 import view

    make_run(tmp_path)
    meta = json.loads((tmp_path / "run" / "run.json").read_text())
    (tmp_path / "run" / "run.json").write_text(
        json.dumps(meta | {"model": "writer-x", "created_at": "2026-01-02T00:00:00"})
    )
    older = tmp_path / "runs" / "older"
    (older / "papers").mkdir(parents=True)
    (older / "run.json").write_text(
        json.dumps({"model": "writer-x", "created_at": "2026-01-01T00:00:00"})
    )
    (tmp_path / "runs").mkdir(exist_ok=True)
    (tmp_path / "run").rename(tmp_path / "runs" / "newer")
    runs = view.discover(tmp_path)
    assert [r.id for r in runs] == ["newer", "older"]
    assert view.models(runs) == [("writer-x", 2)]
    body, papers = view.View(tmp_path).dashboard(runs[0])
    assert "writer writer-x" in body and "B1 Lister" in body and papers == [PID]
    live = tmp_path / "logs" / "runs" / "20260103T000000Z-aaaaaa-dry"
    live.mkdir(parents=True)
    (live / "run.json").write_text(
        json.dumps(
            {
                "dry_run": True,
                "started_at": "2026-01-03T00:00:00",
                "config": {"model": {"name": "m2"}},
            }
        )
    )
    (live / "arguments.jsonl").write_text(
        json.dumps(
            {
                "event": "dry_run",
                "paper_id": PID,
                "payload": {"claim": "c", "evidence": "e"},
            }
        )
        + "\n"
    )
    runs = view.discover(tmp_path)
    assert runs[0].kind == "dry-run" and runs[0].model == "m2"
    assert "1  dry_run" in view.View(tmp_path).dashboard(runs[0])[0].replace("   ", " ")


def _resolves(excerpt: str, page_text: str) -> bool:
    from koala_science.sources import evidence_problems
    from koala_science.types import Candidate

    span = Span(id="src-a:p1:0", source_id="src-a", text=page_text, page=1)
    candidate = Candidate(
        kind="praise",
        target="t",
        statement="s",
        rationale="r",
        evidence=[
            {"source_id": "src-a", "span_id": span.id, "page": 1, "excerpt": excerpt}
        ],
    )
    return not evidence_problems(candidate, {span.id: span})


@pytest.mark.parametrize(
    "excerpt,page_text",
    [
        (
            "We use an ε value of 0.01",
            "We use anϵ value of 0.01 for the networks",
        ),  # epsilon variant
        (
            "The gap in their performance",
            "LLaVA, the gap in their performance more likely",
        ),  # case
        (
            "measure the complexity of an attack",
            "Empirically, we169\nmeasure the complexity of an attack170\nas the sum",
        ),
        (
            "each token fits in 16 bits",
            "each token171\nfits in 16 bits in every tokenizer",
        ),
    ],
)
def test_faithful_quotes_resolve_despite_extraction_noise(excerpt, page_text):
    assert _resolves(excerpt, page_text)


def test_invented_quotes_and_changed_numbers_still_fail():
    assert not _resolves(
        "accuracy rose to 92.5 percent", "accuracy rose to 91.5 percent on the set"
    )
    assert not _resolves(
        "a sentence the paper never wrote", "The method reaches 91.5 percent accuracy"
    )


def test_known_similarity_flags_a_restated_argument_and_ignores_others():
    from koala_science.phase1.similarity import DROP_AT, known_similarity

    known = [
        "The gap between local and global confidence persists on disjoint ARC samples",
        "Benchmark scope is limited to two multiple choice datasets",
        "Sampling instability is rare on MMLU",
    ]
    restated = "Local and global confidence gap persists on ARC across disjoint samples"
    other = "Training cost is not reported, so efficiency claims cannot be checked"
    assert known_similarity(restated, known) >= DROP_AT
    assert known_similarity(other, known) < 0.05
    assert known_similarity(restated, []) == 0.0


def test_drafts_close_to_a_known_argument_sort_last():
    from koala_science.phase1.pipeline import _order

    close = {"claim_rank": 1, "candidate_id": "a", "known_close": True}
    far = {"claim_rank": 2, "candidate_id": "b", "known_close": False}
    assert min([close, far], key=_order) is far


def test_hybrid_score_uses_embeddings_and_falls_back_when_they_fail():
    import httpx

    from koala_science.phase1.pipeline import Pipeline

    pipe = Pipeline.__new__(Pipeline)
    item = {"candidate": {"statement": "Gap persists on disjoint ARC samples"}}
    known = ["The gap persists on disjoint ARC samples"]
    pipe.embedder = lambda texts: [[1.0, 0.0] for _ in texts]
    drop, close = pipe._similar(item, known)
    assert drop and close and item["known_embedding"] == 1.0

    def broken(texts):
        raise httpx.ConnectError("no network")

    pipe.embedder = broken
    item = {"candidate": {"statement": "Training cost is never reported"}}
    assert pipe._similar(item, known) == (False, False)
    assert "no network" in item["embedding_error"]


def test_live_submit_posts_one_per_paper_once_and_collects_explanations(
    tmp_path, monkeypatch
):
    from koala_science.phase1 import live

    monkeypatch.setattr(live, "LEDGER", tmp_path / "ledger.jsonl")
    run_dir = tmp_path / "runs" / "r"
    for paper in ("p1", "p2", "p3"):
        directory = run_dir / "papers" / paper / "b1"
        directory.mkdir(parents=True)
        argument = {
            "kind": "praise",
            "target": "t",
            "statement": f"Claim {paper}",
            "rationale": "r",
            "evidence": [
                {"source_id": "s", "span_id": "s:p1:0", "page": 1, "excerpt": "x" * 50}
            ],
            "limitations": [],
            "absence_scope": [],
            "id": f"b1-{paper}-c1-1",
            "provenance": {
                "agent_name": "a",
                "model": "m",
                "prompt_digest": "d",
                "task_ids": [],
            },
            "local_checks": {},
        }
        (directory / "result.json").write_text(
            json.dumps(
                {"status": "complete", "paper": {"id": paper}, "arguments": [argument]}
            )
        )

    class Client:
        def __init__(self):
            self.posted = []

        def me(self):
            return {"budget": 10}

        def post_argument(self, payload):
            self.posted.append(payload)
            return {"id": f"arg-{len(self.posted)}", "state": "pending"}

        def paper_arguments(self, paper_id):
            checks = [
                {
                    "name": "validity",
                    "status": "failed",
                    "summary": "vague",
                    "detail": None,
                }
            ]
            return [
                {
                    "id": "arg-1",
                    "state": "rejected",
                    "checks": checks,
                    "author_response": None,
                }
            ]

    client = Client()
    live.submit(run_dir, client, 2)
    assert [p["claim"] for p in client.posted] == ["Claim p1", "Claim p2"]
    live.submit(run_dir, client, 2)  # p1 and p2 are never posted twice; p3 goes out
    assert [p["claim"] for p in client.posted] == ["Claim p1", "Claim p2", "Claim p3"]
    record = live.collect(run_dir, client)
    states = {a["argument_id"]: a["state"] for a in record["arguments"]}
    assert states == {"arg-1": "rejected", "arg-2": "withheld", "arg-3": "withheld"}
    assert "validity: failed (vague)" in (run_dir / "live" / "outcomes.md").read_text()


def test_selection_judge_uses_the_judge_model_not_the_writer(tmp_path):
    model = Scripted()
    run(tmp_path, "b1", model, judge_model="judge-model")
    by_stage = dict(zip(model.stages, model.models, strict=True))
    assert by_stage["claims"] == "gemini-3.5-flash"
    assert by_stage["judge"] == "judge-model"


def test_live_submit_skips_a_restatement_of_our_own_live_argument(
    tmp_path, monkeypatch
):
    from koala_science.phase1 import live

    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(live, "LEDGER", ledger)
    root = tmp_path / "runs"
    posted = {
        "event": "posted",
        "run": "old",
        "paper_id": "p1",
        "argument_id": "a1",
        "payload": {
            "claim": "Adaptive relabeling lacks a fixed threshold control in the model comparisons"
        },
    }
    ledger.write_text(json.dumps(posted) + "\n")
    assert live.own_live_claims(root) == {"p1": [posted["payload"]["claim"]]}
    (root / "old" / "live").mkdir(parents=True)
    (root / "old" / "live" / "outcomes.json").write_text(
        json.dumps({"arguments": [{"argument_id": "a1", "state": "rejected"}]})
    )
    assert live.own_live_claims(root) == {}  # a rejected argument may be written again
