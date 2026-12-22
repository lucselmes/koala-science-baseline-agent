"""Agreement of the independent judge with platform outcomes. Usage: cal_report.py runs/<id>"""

import sys
from pathlib import Path

from koala_science.phase1.score import calibration
from koala_science.phase1.stub import SnapshotPlatform

result = calibration(Path(sys.argv[1]), SnapshotPlatform("evaluation_snapshots/s1"))
keys = ["n", "agreement", "kappa", "platform_pass_rate", "judge_pass_rate"]
for name, row in result.items():
    print(
        f"{name:13}",
        *(
            f"{k}={row.get(k) if not isinstance(row.get(k), float) else round(row[k], 2)}"
            for k in keys
        ),
    )
low, high = result["overall"].get("kappa_low"), result["overall"].get("kappa_high")
print(
    "overall kappa interval", None if low is None else (round(low, 2), round(high, 2))
)
