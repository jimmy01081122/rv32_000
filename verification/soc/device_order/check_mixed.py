"""Cross the 12-bit ROB sequence wrap with interleaved RAM and device traffic."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path("verification/soc").resolve()))
from check_mmio_order import ADDRESS, EXIT, digest, requests

SOURCE = Path(__file__).with_name("mixed.S")
RAM = 0x80010000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="riscv-none-elf-gcc")
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    summary = out / "summary.json"
    summary.unlink(missing_ok=True)
    elf, vcd, trace, audit = [out / name for name in ("mixed.elf", "core.vcd", "commit.trace", "audit.json")]
    for f in (vcd, trace, audit):
        f.unlink(missing_ok=True)
    subprocess.run([args.cc, "-march=rv32imf_zicsr", "-mabi=ilp32f", "-nostdlib",
                    "-Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start", SOURCE, "-o", elf], check=True)
    cmd = [args.sim, f"+elf={elf}", f"+vcd={vcd}", f"+trace={trace}", f"+memory-audit={audit}",
           "+core-period-ps=10000", "+imem-response-ps=30000", "+imem-interval-ps=10000",
           "+dmem-ready-period=5", "+dmem-response-ps=90000", "+max-cycles=120000"]
    with (out / "sim.log").open("w") as log:
        subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    log = (out / "sim.log").read_text()
    if "TRAP encountered" in log or log.count("SIM_EXIT received with code: 0 ") != 1:
        raise ValueError("Unexpected trap or termination")
    bus = list(requests(vcd))
    memory = json.loads(audit.read_text())
    if len(bus) != memory["dmem_requests"] or len(bus) != memory["dmem_responses"]:
        raise ValueError("Bus/response count mismatch")
    # Frozen timing: each independent RAM read passes the DIVU-dependent
    # device accesses. The predictor also starts the unretired 257th trip.
    ram_read = (RAM, 0, 15, 0)
    expected = []
    for n in range(1, 257):
        expected.extend([ram_read, (ADDRESS, 0, 15, 0), (ADDRESS + 4, 0, 15, 0),
                         (ADDRESS + 8, 1, 15, n), (ADDRESS + 8, 0, 15, 0),
                         (ADDRESS + 12, 1, 15, n)])
    expected.extend([ram_read, (EXIT, 1, 15, 0)])
    if bus != expected:
        raise ValueError("Dropped, duplicated, reordered or unexpected transaction")
    insns = [int(i, 16) for i in re.findall(r"^core 0: 0x\w+ \(0x(\w+)\)", trace.read_text(), re.M)]
    if insns.count(0x0004ae03) != 256:  # lw t3,0(s1)
        raise ValueError("RAM retirement count")
    opcodes = [i & 127 for i in insns]
    if (len(insns) <= 4096 or opcodes.count(3) != 768 or opcodes.count(7) != 256
            or opcodes.count(35) != 257 or opcodes.count(39) != 256 or opcodes.count(15) != 256):
        raise ValueError("Retired work mismatch")
    result = dict(sim=digest(args.sim), elf=digest(elf), trace=digest(trace),
                  retired=len(insns), device_reads=768, device_writes=512, accepted_ram_reads=257, retired_ram_reads=256)
    summary.write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    main()
