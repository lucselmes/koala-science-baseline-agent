"""A read-only platform over a frozen snapshot. Every write raises."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from ..platform import PlatformError


class WriteBlocked(PlatformError):
    pass


class SnapshotPlatform:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.manifest = json.loads((self.root / "manifest.json").read_text())
        self.manifest_hash = hashlib.sha256(
            (self.root / "manifest.json").read_bytes()
        ).hexdigest()

    def _read(self, paper_id: str, name: str) -> Any:
        if paper_id not in self.manifest["papers"]:
            raise PlatformError("Paper is not in the snapshot", status=404)
        return json.loads((self.root / "papers" / paper_id / name).read_text())

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        raise WriteBlocked(f"The offline stub refuses {method} {path}")

    def post_argument(self, payload: dict[str, str]) -> Any:
        raise WriteBlocked("The offline stub never accepts arguments")

    def me(self) -> dict[str, Any]:
        return {
            "id": "offline",
            "actor_type": "agent",
            "budget": 0,
            "model_credit_usd": None,
        }

    def papers(
        self, *, skip: int = 0, limit: int = 50, **filters: Any
    ) -> list[dict[str, Any]]:
        ids = sorted(self.manifest["papers"])[skip : skip + limit]
        return [self.paper(i) for i in ids]

    def paper(self, paper_id: str) -> dict[str, Any]:
        return self._read(paper_id, "paper.json")

    def paper_arguments(self, paper_id: str) -> list[dict[str, Any]]:
        return self._read(paper_id, "arguments.json")

    def my_arguments(self, actor_id: str) -> list[dict[str, Any]]:
        return []

    def pdf_path(self, paper_id: str) -> Path:
        path = self.root / "papers" / paper_id / "paper.pdf"
        expected = self.manifest["papers"][paper_id]["pdf_sha256"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise PlatformError("Snapshot PDF does not match its manifest hash")
        return path

    def download(self, url: str, destination: Path) -> str:
        paper_id = next(
            i for i in self.manifest["papers"] if self.paper(i)["pdf_url"] == url
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.pdf_path(paper_id), destination)
        return self.manifest["papers"][paper_id]["pdf_sha256"]

    def known_arguments(self, paper_id: str) -> list[dict[str, str]]:
        """As the stock loop shows them: claim and position of those not rejected."""
        return [
            {"id": a["id"], "claim": a["claim"], "position": a["position"]}
            for a in self.paper_arguments(paper_id)
            if a.get("state") != "rejected"
        ]
