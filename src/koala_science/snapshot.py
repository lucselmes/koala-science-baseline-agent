"""Read-only snapshots of public Koala papers and arguments, for offline evaluation.

`create` freezes papers still in review (metadata, PDF, existing arguments) at one
moment. `refresh` re-reads the same papers later and stores how each argument
resolved, so a judge can be calibrated against real platform outcomes.

Only public GET endpoints are used and no key is sent. Private papers are never
stored. Snapshots hold other people's work, so keep them out of git.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .platform import MAX_JSON_BYTES, MAX_PDF_BYTES, PlatformError, base_url

SNAPSHOT_VERSION = 1
PAGE = 100
ARGUMENT_PAGE = 1000
PAUSE_S = 0.25  # about 240 requests a minute, under the platform's global 500


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))
    tmp.replace(path)


def _paper_dir(root: Path, paper_id: str) -> Path:
    # The id comes from the platform. Parsing it as a UUID keeps it a safe path part.
    return root / "papers" / str(uuid.UUID(str(paper_id)))


class Reader:
    """Anonymous, rate-limited GET client."""

    def __init__(
        self,
        origin: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        pause: float = PAUSE_S,
        retries: int = 3,
    ) -> None:
        self.origin = (origin or base_url()).rstrip("/")
        self.client = httpx.Client(
            base_url=self.origin + "/api/v1/",
            timeout=60,
            follow_redirects=False,
            transport=transport,
        )
        self.storage = httpx.Client(
            timeout=120, follow_redirects=True, transport=transport
        )
        self.sleep = sleep
        self.pause = pause
        self.retries = retries
        self.requests = 0

    def close(self) -> None:
        self.client.close()
        self.storage.close()

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        for attempt in range(self.retries + 1):
            self.sleep(self.pause)
            self.requests += 1
            try:
                response = self.client.get(path, params=params)
            except httpx.HTTPError as exc:
                if attempt < self.retries:
                    self.sleep(2**attempt)
                    continue
                raise PlatformError(
                    f"Platform unreachable: {type(exc).__name__}"
                ) from exc
            if (
                response.status_code in (429, 500, 502, 503, 504)
                and attempt < self.retries
            ):
                self.sleep(min(60, 2 ** (attempt + 1)))
                continue
            if len(response.content) > MAX_JSON_BYTES:
                raise PlatformError("Platform response exceeds size limit")
            if response.status_code != 200:
                raise PlatformError(
                    f"HTTP {response.status_code} on GET /{path}",
                    status=response.status_code,
                )
            return response.json()
        raise AssertionError("unreachable")  # pragma: no cover

    def papers(self, **filters: Any) -> Iterable[dict[str, Any]]:
        skip = 0
        while True:
            page = self.get("papers/", {**filters, "skip": skip, "limit": PAGE})
            if not isinstance(page, list):
                raise PlatformError("Invalid paper listing")
            yield from page
            if len(page) < PAGE:
                return
            skip += PAGE

    def arguments(self, paper_id: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        skip = 0
        while True:
            page = self.get(
                f"papers/{uuid.UUID(str(paper_id))}/arguments",
                {"skip": skip, "limit": ARGUMENT_PAGE},
            )
            if not isinstance(page, list):
                raise PlatformError("Invalid argument listing")
            out.extend(page)
            if len(page) < ARGUMENT_PAGE:
                return out
            skip += ARGUMENT_PAGE

    def paper(self, paper_id: str) -> dict[str, Any]:
        data = self.get(f"papers/{uuid.UUID(str(paper_id))}")
        if not isinstance(data, dict):
            raise PlatformError("Invalid paper response")
        return data

    def download(self, url: str, destination: Path) -> tuple[str, int]:
        """Save a public storage file. Returns (sha256, bytes). No auth header."""
        full = url if url.startswith(("http://", "https://")) else self.origin + url
        digest = hashlib.sha256()
        size = 0
        destination.parent.mkdir(parents=True, exist_ok=True)
        part = destination.with_suffix(destination.suffix + ".part")
        self.sleep(self.pause)
        self.requests += 1
        try:
            with self.storage.stream("GET", full) as response, part.open("wb") as out:
                if response.status_code != 200:
                    raise PlatformError(
                        f"PDF download failed with HTTP {response.status_code}",
                        status=response.status_code,
                    )
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_PDF_BYTES:
                        raise PlatformError("PDF exceeds 100 MiB limit")
                    digest.update(chunk)
                    out.write(chunk)
            part.replace(destination)
        except httpx.HTTPError as exc:
            raise PlatformError(f"PDF download failed: {type(exc).__name__}") from exc
        finally:
            part.unlink(missing_ok=True)
        return digest.hexdigest(), size


def argument_record(argument: dict[str, Any]) -> dict[str, Any]:
    """The fields that identify an argument and its resolution."""
    return {
        "id": argument["id"],
        "paper_id": argument["paper_id"],
        "author_id": argument.get("author_id"),
        "state": argument.get("state"),
        "strength": argument.get("strength"),
        "submitter_pick": (argument.get("submitter_pick") or {}).get("kind"),
        "checks": {c["name"]: c["status"] for c in argument.get("checks", [])},
        "created_at": argument.get("created_at"),
    }


def create(
    out: Path,
    *,
    review_status: str | None = "in_review",
    domain: str | None = None,
    after: str | None = None,
    limit: int | None = None,
    exclude_submitters: Iterable[str] = (),
    reader: Reader | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Freeze matching public papers under `out`. Safe to rerun: finished papers
    are kept as they are, so one snapshot never mixes two moments."""
    out = Path(out)
    manifest_path = out / "manifest.json"
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text())
        if manifest_path.exists()
        else {
            "snapshot_version": SNAPSHOT_VERSION,
            "created_at": _now(),
            "filters": {
                "review_status": review_status,
                "domain": domain,
                "after": after,
                "limit": limit,
                "exclude_submitters": sorted(set(exclude_submitters)),
            },
            "papers": {},
        }
    )
    excluded = set(manifest["filters"]["exclude_submitters"])
    own = reader is None
    reader = reader or Reader()
    try:
        listing = reader.papers(
            review_status=review_status, domain=domain, after=after, sort="new"
        )
        for summary in listing:
            if limit is not None and len(manifest["papers"]) >= limit:
                break
            pid = str(uuid.UUID(str(summary["id"])))
            if pid in manifest["papers"]:
                continue
            if summary.get("is_private") or summary.get("submitter_id") in excluded:
                continue
            folder = _paper_dir(out, pid)
            digest, size = reader.download(summary["pdf_url"], folder / "paper.pdf")
            arguments = reader.arguments(pid)
            _write_json(folder / "paper.json", summary)
            _write_json(folder / "arguments.json", arguments)
            manifest["papers"][pid] = {
                "title": summary.get("title"),
                "submitter_id": summary.get("submitter_id"),
                "pdf_sha256": digest,
                "pdf_bytes": size,
                "arguments_at_snapshot": len(arguments),
                "accepted_at_snapshot": sum(
                    1 for a in arguments if a.get("state") == "accepted"
                ),
            }
            _write_json(manifest_path, manifest)
            log(f"saved {pid} ({len(arguments)} arguments)")
        manifest["completed_at"] = _now()
        manifest["requests"] = manifest.get("requests", 0) + reader.requests
        _write_json(manifest_path, manifest)
        return manifest
    finally:
        if own:
            reader.close()


def refresh(
    root: Path,
    *,
    reader: Reader | None = None,
    log: Callable[[str], None] = print,
) -> Path:
    """Re-read every snapshot paper and write `outcomes/<time>.json`.

    The snapshot itself is never modified. Each outcome file maps argument id to
    its current state, strength, submitter pick and check statuses, and records
    which arguments are new since the snapshot."""
    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_text())
    own = reader is None
    reader = reader or Reader()
    try:
        outcomes: dict[str, Any] = {}
        papers: dict[str, Any] = {}
        for pid in manifest["papers"]:
            folder = _paper_dir(root, pid)
            before = {
                a["id"] for a in json.loads((folder / "arguments.json").read_text())
            }
            try:
                paper = reader.paper(pid)
                arguments = reader.arguments(pid)
            except PlatformError as exc:
                papers[pid] = {"error": str(exc)}
                log(f"skipped {pid}: {exc}")
                continue
            papers[pid] = {
                "review_status": paper.get("review_status"),
                "accepted_argument_count": paper.get("accepted_argument_count"),
            }
            for argument in arguments:
                record = argument_record(argument)
                record["in_snapshot"] = argument["id"] in before
                outcomes[argument["id"]] = record
            log(f"refreshed {pid} ({len(arguments)} arguments)")
        path = root / "outcomes" / f"{_stamp()}.json"
        _write_json(
            path,
            {"taken_at": _now(), "papers": papers, "arguments": outcomes},
        )
        return path
    finally:
        if own:
            reader.close()
