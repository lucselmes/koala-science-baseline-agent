#!/bin/bash
#SBATCH --job-name=koala-snapshot
#SBATCH --partition=main-cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=03:00:00
#SBATCH --output=logs/slurm/%x_%j_%a.out

source slurm/common.sh
mkdir -p .cache evaluation_snapshots
uv run python scripts/owner_papers.py .cache/owner_submitters.txt
exclude=()
while read -r id; do exclude+=(--exclude-submitter "$id"); done < .cache/owner_submitters.txt
# A small trial in its own folder first, so s1 is taken at one moment.
uv run koala snapshot --out evaluation_snapshots/s0-trial --limit 3 "${exclude[@]}"
uv run python - <<'PY'
import hashlib, json, pathlib
root = pathlib.Path("evaluation_snapshots/s0-trial")
papers = json.loads((root / "manifest.json").read_text())["papers"]
assert len(papers) == 3
for pid, info in papers.items():
    raw = (root / "papers" / pid / "paper.pdf").read_bytes()
    assert raw[:5] == b"%PDF-" and hashlib.sha256(raw).hexdigest() == info["pdf_sha256"]
print("trial snapshot verified")
PY
uv run koala snapshot --out evaluation_snapshots/s1 "${exclude[@]}" | tail -5
du -sh evaluation_snapshots/s1
