"""Package the raw evidence for the paired C/D review after both cores pass the audit."""
import argparse
from pathlib import Path

from compare_physical import compare, read, require
from checkpoint import pack, pack_physical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--c-root", type=Path, required=True)
    parser.add_argument("--d-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    croot, droot, out = args.c_root.resolve(), args.d_root.resolve(), args.out.resolve()
    c = croot / "build/experiments/lsu-c-head-v1"
    d = droot / "build/experiments/lsu-d-head-store-v1"
    require(compare(c, d) == read(out / "comparison.json"), "comparison changed")
    pack_physical(croot, c, out, "C")
    pack(croot, out, "lowering", [c / "lowering" / name for name in ("C.v", "C.lowering.json", "C.lowering.log")])
    for root, folder, candidate in [(croot, c, "C"), (droot, d, "D")]:
        files = (folder / "guard/matched-pairs-ss").rglob("*")
        pack(root, out, "paired-SS-" + candidate, [p for p in files if p.is_file()])


if __name__ == "__main__":
    main()
