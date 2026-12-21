set -euo pipefail
source ~/.config/koala/secrets.env
cd "$SLURM_SUBMIT_DIR"

# Non-secret: a project cache on scratch (the home cache had a broken entry).
export UV_CACHE_DIR="${SCRATCH:-$HOME/.cache}/koala-uv-cache"
export UV_LINK_MODE=copy
