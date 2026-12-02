"""Bundle completed D stages or cases and verify every archived byte."""
import argparse
import gzip
import hashlib
import json
import tarfile
import tempfile
from pathlib import Path

EXPERIMENT = "lsu-d-head-store-v1"
def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1 << 20), b""):
        h.update(block)
    return h.hexdigest()

def pack(root, directory, name, files):
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / (name + ".tar.gz")
    if output.exists():
        return
    paths = sorted(set(files))
    if not paths:
        raise ValueError("empty checkpoint " + name)
    with tempfile.NamedTemporaryFile(dir=directory) as temporary:
        with gzip.GzipFile(fileobj=temporary, mode="wb", filename="", mtime=0) as zipped:
            with tarfile.open(fileobj=zipped, mode="w|") as archive:
                for p in paths:
                    if not p.is_file() or p.is_symlink():
                        raise ValueError("missing or nonregular input " + str(p))
                    entry = archive.gettarinfo(str(p), str(p.relative_to(root)))
                    entry.uid = entry.gid = entry.mtime = 0
                    entry.uname = entry.gname = ""
                    with p.open("rb") as source:
                        archive.addfile(entry, source)
        temporary.flush()
        with tarfile.open(temporary.name, "r:gz") as archive:
            if archive.getnames() != [str(p.relative_to(root)) for p in paths]:
                raise ValueError("member list changed")
            for p in paths:
                with p.open("rb") as source, archive.extractfile(str(p.relative_to(root))) as archived:
                    if digest(source) != digest(archived):
                        raise ValueError("archived bytes differ " + str(p))
        import shutil
        shutil.copyfile(temporary.name, output.with_suffix(".tmp"))
        output.with_suffix(".tmp").replace(output)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    root = args.root.resolve()
    base = root / "build/experiments" / EXPERIMENT
    out = args.out.resolve()
    for stage in ["build-v1", "pins", "qualification-v1"]:
        path = base / stage
        summary = path / "summary.json"
        if not summary.exists() or not json.loads(summary.read_bytes()).get("passed"):
            continue
        files = [p for p in path.rglob("*") if p.is_file() and (
            stage == "qualification-v1" or p.suffix in {".log", ".json", ".dat"} or
            p.name in {"rv32_ooo_sim", "Vhead_store_top"})]
        pack(root, out, stage, files)
    measurement = base / "measurement-10000ps-v1"
    if not (measurement / "summary.json").is_file():
        return
    report = json.loads((measurement / "summary.json").read_bytes())
    for row in report["records"]:
        if not row["passed"]:
            continue
        case = measurement / row["family"] / row["name"]
        pack(root, out / row["family"], row["name"], [case / name for name in
             ("input.elf", "dut.log", "profile.json", "memory.json")])
    (out / "measurement-progress.json").write_text(json.dumps(report, indent=2) + "\n")
    if report["passed"]:
        pack(root, out, "measurement-summary", [measurement / "summary.json"])
if __name__ == "__main__":
    main()
