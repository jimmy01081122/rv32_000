"""Check the two observed RTL trajectories and summarize the boot-to-submit interval."""
import hashlib
import json
from pathlib import Path
import re
import zlib

out = Path(__file__).resolve().parents[3] / "build/soc/s2"
length = 240 * 320 * 2


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metric(log):
    match = re.search(r'^submit 1 at (\d+) fetch=(\d+) i_hits=(\d+) loads=(\d+) '
                      r'd_hits=(\d+) reads=(\d+) fills=(\d+) writes=(\d+)$', log, re.M)
    if not match:
        raise ValueError("missing first-submission counters")
    keys = ["cycle", "external_ifetch", "i_hits", "cacheable_loads", "d_hits",
            "single_read_addresses", "line_read_addresses", "completed_writes"]
    record = dict(zip(keys, map(int, match.groups())))
    record["requested_read_bytes"] = (record["single_read_addresses"] * 4 +
                                     record["line_read_addresses"] * 32)
    return record


def check_scan(log, first):
    events = re.findall(r'^frame (\d+) at (\d+) bursts (\d+) ack (\d+)$', log, re.M)
    if len(events) != 5:
        raise ValueError("expected five completed frames")
    for index, event in enumerate(events, 1):
        expected = (index, first + (index * 100000000 + 29) // 30,
                    index * 4800, min(8, index * 2))
        if tuple(map(int, event)) != expected:
            raise ValueError((event, expected))


base = metric((out / "baseline.log").read_text())
cached = metric((out / "cached.log").read_text())
check_scan((out / "scan.log").read_text(), base["cycle"])
check_scan((out / "cached.log").read_text(), cached["cycle"])
if base["completed_writes"] != cached["completed_writes"] or base["line_read_addresses"]:
    raise ValueError("unexpected change to stores or bypass path")
if not (cached["i_hits"] and cached["d_hits"] and cached["line_read_addresses"]):
    raise ValueError("caches not exercised")
frames = (out / "frames.rgb565").read_bytes()
if len(frames) != 5 * length or frames != (out / "cached.rgb565").read_bytes():
    raise ValueError("missing or different pixels")
summary = {
    "sha256": {f: digest((out / f).read_bytes()) for f in ("counter.img", "boot.bin", "frames.rgb565")},
    "frame_crc32": [f"{zlib.crc32(frames[i:i+length]):08X}" for i in range(0, len(frames), length)],
    "bypass": base, "cache": cached,
    "first_submission_speedup": round(base["cycle"] / cached["cycle"], 6),
}
print(json.dumps(summary, indent=2))
