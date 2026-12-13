"""Match normal and assertion results without relying on matching binaries."""
import hashlib
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
modes = ("normal", "assert")
report = {"pins": (out / "pins.log").read_text().splitlines()[-1]}
if not report["pins"].startswith("PASS "):
    raise ValueError("LSU pin test incomplete")
for suite in ("native", "fault", "mixed"):
    results, binaries = [], {}
    for mode in modes:
        record = json.loads((out / f"{suite}-{mode}" / "summary.json").read_text())
        binaries[mode] = record.pop("sim_sha256" if suite == "native" else "sim")
        results.append(record)
    if results[0] != results[1] or report.setdefault("simulators", binaries) != binaries:
        raise ValueError(f"normal/assert mismatch: {suite}")
    row = results[0]
    if suite == "mixed":
        report[suite] = row
    else:
        cases = row["cases"]
        if len(cases) != (8 if suite == "native" else 40) or row.get("violations"):
            raise ValueError(f"incomplete or failed suite: {suite}")
        report[suite] = dict(count=len(cases),
                             results_sha256=hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest())
(out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
print("Native device ordering: normal and assertion results agree")
