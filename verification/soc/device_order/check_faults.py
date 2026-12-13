"""Check retirement, synchronous trap CSRs and every accepted request."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path("verification/soc").resolve()))
from check_mmio_order import requests, digest, EXIT

SOURCE = Path(__file__).with_name("fault.S")
PAGE = 0x40000000
RAM = 0x80001000
# Operation, effective address, expected cause and optional injected bus error.
CASES = [
    ("lb", PAGE + 1, 5, None), ("lbu", PAGE + 3, 5, None),
    ("lh", PAGE + 2, 5, None), ("lhu", PAGE, 5, None),
    ("sb", PAGE, 7, None), ("sh", PAGE + 2, 7, None),
    ("lw", PAGE + 1, 4, None), ("sw", PAGE + 3, 6, None),
    ("lh", PAGE + 1, 4, None), ("sh", PAGE + 1, 6, None),
    ("flw", PAGE + 2, 4, None), ("fsw", PAGE + 2, 6, None),
    ("sw", RAM + 1, 6, None), ("sh", RAM + 1, 6, None),
    ("lw", RAM, 5, "load"), ("sw", RAM, 7, "store"),
    ("lw", PAGE + 8, 5, "load"), ("sw", PAGE + 8, 7, "store"),
    ("flw", PAGE + 12, 5, "load"), ("fsw", PAGE + 12, 7, "store"),
]


def build(cc, nm, path, op, address, cause):
    reg = "ft0" if op.startswith("f") else "s3"
    subprocess.run([cc, "-march=rv32imf_zicsr", "-mabi=ilp32f", "-nostdlib",
                    "-Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start",
                    f"-DADDRESS={address}", f"-DCAUSE={cause}",
                    f"-DACCESS={op} {reg}, 0(s0)", SOURCE, "-o", path], check=True)
    symbols = subprocess.check_output([nm, path], text=True)
    return {name: int(addr, 16) for addr, _, name in
            (line.split() for line in symbols.splitlines() if len(line.split()) == 3)}


def run(sim, elf, syms, path, address, cause, inject, ready, latency):
    path.mkdir(parents=True, exist_ok=True)
    trace, vcd, audit = [path / name for name in ("commit.trace", "core.vcd", "audit.json")]
    for output in (trace, vcd, audit):
        output.unlink(missing_ok=True)
    cmd = [sim, f"+elf={elf}", f"+trace={trace}", f"+vcd={vcd}", f"+memory-audit={audit}",
           "+max-cycles=2000", f"+dmem-ready-period={ready}", "+core-period-ps=10000",
           "+imem-response-ps=10000", "+imem-interval-ps=10000", f"+dmem-response-ps={latency*10000}"]
    if inject:
        cmd.append(f"+dmem-fault-{inject}={address:#x}")
    with (path / "sim.log").open("w") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=15)
    log = (path / "sim.log").read_text()
    traps = re.findall(r"TRAP encountered.*PC=0x(\w+).*cause=0x(\w+) tval=0x(\w+)", log)
    if traps != [(f"{syms['fault_pc']:x}", f"{cause:x}", f"{address:x}")] or log.count("SIM_EXIT received with code: 0 ") != 1:
        raise ValueError(f"{path} unexpected exit/trap: {traps}")
    pcs = [int(pc, 16) for pc in re.findall(r"^core 0: 0x(\w+)", trace.read_text(), re.M)]
    if any(syms[name] in pcs for name in ("fault_pc", "younger_read", "younger_write")) or any(
            pcs.count(syms[name]) != 1 for name in ("handler", "resume")):
        raise ValueError(f"{path} imprecise trap or missing recovery")
    bus = list(requests(vcd))
    expected = [(PAGE + 0xffc, 0, 15, 0), (EXIT, 1, 15, 0)]
    if inject:
        store = int(inject == "store")
        expected.insert(0, (address, store, 15, 0x54321 if store else 0))
    memory = json.loads(audit.read_text())
    if bus != expected or not (memory["dmem_requests"] == memory["dmem_responses"] == len(bus)):
        raise ValueError(f"{path} bus mismatch: {bus}")
    return dict(name=path.name, elf=digest(elf), cause=cause, tval=hex(address),
                trace=digest(trace), accepted=bus)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="riscv-none-elf-gcc")
    parser.add_argument("--nm", default="riscv-none-elf-nm")
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = args.out / "summary.json"
    summary.unlink(missing_ok=True)
    results = []
    for op, address, cause, inject in CASES:
        label = f"{op}-{address:08x}"
        elf = args.out / (label + ".elf")
        syms = build(args.cc, args.nm, elf, op, address, cause)
        for ready, latency in [(1, 1), (5, 9)]:
            path = args.out / f"{label}-r{ready}-d{latency}"
            results.append(run(args.sim, elf, syms, path, address, cause, inject, ready, latency))
    summary.write_text(json.dumps(dict(sim=digest(args.sim), source=digest(SOURCE), cases=results), indent=2) + "\n")
    print(f"{len(results)} device and RAM fault cases passed")


if __name__ == "__main__":
    main()
