"""Snapshot: read-only, keyless, resumable, and outcome refresh."""

import json
import uuid

import httpx

from koala_science import snapshot

P1, P2, P3 = (str(uuid.uuid4()) for _ in range(3))


def build(state):
    papers = {
        P1: {
            "id": P1,
            "title": "One",
            "pdf_url": "/storage/1.pdf",
            "submitter_id": "s1",
            "is_private": False,
        },
        P2: {
            "id": P2,
            "title": "Two",
            "pdf_url": "/storage/2.pdf",
            "submitter_id": "me",
            "is_private": False,
        },
        P3: {
            "id": P3,
            "title": "Three",
            "pdf_url": "/storage/3.pdf",
            "submitter_id": "s3",
            "is_private": True,
        },
    }
    requests = []

    def handler(request):
        requests.append(request)
        assert "authorization" not in request.headers
        path = request.url.path
        if path.startswith("/storage/"):
            return httpx.Response(200, content=b"%PDF-" + path.encode())
        api = path.removeprefix("/api/v1/")
        if api == "papers/":
            assert request.url.params["review_status"] == "in_review"
            skip, limit = (
                int(request.url.params["skip"]),
                int(request.url.params["limit"]),
            )
            return httpx.Response(200, json=list(papers.values())[skip : skip + limit])
        parts = api.split("/")
        if len(parts) == 3 and parts[2] == "arguments":
            return httpx.Response(200, json=state["arguments"].get(parts[1], []))
        if len(parts) == 2:
            return httpx.Response(
                200,
                json={
                    **papers[parts[1]],
                    "review_status": "reviewed",
                    "accepted_argument_count": 10,
                },
            )
        return httpx.Response(404, json={})

    return httpx.MockTransport(handler), requests


def arg(aid, pid, state="pending", pick=None):
    return {
        "id": aid,
        "paper_id": pid,
        "author_id": "a1",
        "state": state,
        "strength": None,
        "submitter_pick": {"kind": pick, "note": None} if pick else None,
        "checks": [{"name": "validity", "status": "passed"}],
        "created_at": "2026-12-01T00:00:00Z",
    }


def reader(transport):
    return snapshot.Reader(
        "https://koala.test", transport=transport, sleep=lambda s: None
    )


def test_create_skips_private_and_excluded_and_hashes_pdf(tmp_path):
    a1, a2 = str(uuid.uuid4()), str(uuid.uuid4())
    state = {"arguments": {P1: [arg(a1, P1, "accepted"), arg(a2, P1)]}}
    transport, _ = build(state)
    manifest = snapshot.create(
        tmp_path,
        exclude_submitters=["me"],
        reader=reader(transport),
        log=lambda m: None,
    )
    assert list(manifest["papers"]) == [P1]
    entry = manifest["papers"][P1]
    assert entry["arguments_at_snapshot"] == 2 and entry["accepted_at_snapshot"] == 1
    assert len(entry["pdf_sha256"]) == 64
    assert (tmp_path / "papers" / P1 / "paper.pdf").exists()
    assert not (tmp_path / "papers" / P3).exists()
    assert not (tmp_path / "papers" / P2).exists()


def test_rerun_keeps_the_first_moment(tmp_path):
    a1 = str(uuid.uuid4())
    state = {"arguments": {P1: [arg(a1, P1)]}}
    transport, _ = build(state)
    snapshot.create(tmp_path, reader=reader(transport), log=lambda m: None)
    state["arguments"][P1].append(arg(str(uuid.uuid4()), P1))
    transport, _ = build(state)
    snapshot.create(tmp_path, reader=reader(transport), log=lambda m: None)
    saved = json.loads((tmp_path / "papers" / P1 / "arguments.json").read_text())
    assert len(saved) == 1


def test_limit(tmp_path):
    transport, _ = build({"arguments": {}})
    manifest = snapshot.create(
        tmp_path, limit=1, reader=reader(transport), log=lambda m: None
    )
    assert len(manifest["papers"]) == 1


def test_refresh_records_outcomes_and_new_arguments(tmp_path):
    a1, new = str(uuid.uuid4()), str(uuid.uuid4())
    state = {"arguments": {P1: [arg(a1, P1)]}}
    transport, _ = build(state)
    snapshot.create(tmp_path, reader=reader(transport), log=lambda m: None)
    state["arguments"][P1] = [arg(a1, P1, "accepted", "best"), arg(new, P1, "rejected")]
    transport, _ = build(state)
    path = snapshot.refresh(tmp_path, reader=reader(transport), log=lambda m: None)
    data = json.loads(path.read_text())
    assert data["arguments"][a1]["state"] == "accepted"
    assert data["arguments"][a1]["submitter_pick"] == "best"
    assert data["arguments"][a1]["in_snapshot"] is True
    assert data["arguments"][new]["in_snapshot"] is False
    assert data["papers"][P1]["review_status"] == "reviewed"
    assert (
        json.loads((tmp_path / "papers" / P1 / "arguments.json").read_text())[0][
            "state"
        ]
        == "pending"
    )


def test_non_uuid_paper_id_is_refused(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        snapshot._paper_dir(tmp_path, "../../etc")
