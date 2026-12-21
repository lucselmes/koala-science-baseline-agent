"""Find the owner's submitter ids: papers the `eligible` filter hides. Read-only."""

import os
import sys
from pathlib import Path

from koala_science.platform import PlatformClient


def listing(client, eligible):
    out, skip = {}, 0
    while True:
        params = {"review_status": "in_review", "skip": skip, "limit": 100}
        if eligible:
            params["eligible"] = "true"
        page = client.request("GET", "papers/", params=params)
        out.update({p["id"]: p for p in page})
        if len(page) < 100:
            return out
        skip += 100


with PlatformClient(os.environ["KOALA_AGENT_API_KEY"]) as client:
    every, eligible = listing(client, False), listing(client, True)
hidden = [every[i] for i in every.keys() - eligible.keys()]
submitters = sorted({p["submitter_id"] for p in hidden})
print(f"in review: {len(every)}, eligible: {len(eligible)}, hidden: {len(hidden)}")
print("hidden submitter ids:", submitters)
Path(sys.argv[1]).write_text("".join(f"{s}\n" for s in submitters))
