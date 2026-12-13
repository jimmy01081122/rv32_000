"""Screen memory sizes using the archived E runs. This is not a cache simulation."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import tarfile


EVIDENCE = Path(__file__).resolve().parents[1] / "docs/evidence/lsu-e-incoming-head-v1"
RUN = "build/experiments/lsu-e-incoming-head-v1/measurement-10000ps-v1"
LINE_BYTES = 32
BASE = 0x80000000


def footprints():
    archive = EVIDENCE / "functional.tar.gz"
    hashes = dict(line.split()[::-1] for line in (EVIDENCE / "SHA256SUMS").read_text().splitlines())
    if sha256(archive.read_bytes()).hexdigest() != hashes[archive.name]:
        raise ValueError("E archive checksum mismatch")
    with tarfile.open(archive) as tar:
        records = json.load(tar.extractfile(f"{RUN}/summary.json"))["records"]
        if Counter(r["family"] for r in records) != {"embench": 19, "fp32": 8}:
            raise ValueError("Unexpected workload mix")
        for record in records:
            name = record["family"] + "/" + record["name"]
            raw = tar.extractfile(f"{RUN}/{name}/profile.json").read()
            if not record["passed"] or sha256(raw).hexdigest() != record["profile_sha256"]:
                raise ValueError(f"Invalid profile for {name}")
            lines = {int(row["pc"], 16) // LINE_BYTES for row in json.loads(raw)["pcs"]
                     if row["retired"] > 0}
            if not lines:
                raise ValueError(f"No retired instructions for {name}")
            yield name, record["static_image_end"] - BASE, lines


def fits(lines, kib, ways):
    """Can all distinct retired PC lines coexist under modulo set indexing?"""
    sets = kib * 1024 // (ways * LINE_BYTES)
    return max(Counter(line % sets for line in lines).values()) <= ways


def main():
    profiles = list(footprints())
    print("Workload,static image span (B),retired PC line footprint (B)")
    for name, span, lines in profiles:
        print(f"{name},{span},{len(lines) * LINE_BYTES}")
    for kib, ways in [(4, 2), (8, 1), (8, 2), (16, 2)]:
        count = sum(fits(lines, kib, ways) for _, _, lines in profiles)
        print(f"{kib} KiB {ways}-way: {count}/{len(profiles)} fit simultaneously")
    frame = 240 * 320 * 2
    print(f"Double buffer: {2 * frame // 1024} KiB, scan: {frame * 30} B/s")
    print(f"Largest static image plus both frames: {max(r[1] for r in profiles) + 2 * frame} B")


if __name__ == "__main__":
    main()
