"""Compare accepted data-port transactions with retirement on both branch paths."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("mmio_order.S")
ADDRESS = 0x40000000  # Test sentinel only, not an assigned device.
EXIT = 0x10000004


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def requests(vcd):
    """Use the settled low sample before each rising edge, as in sim_main.cpp."""
    ports = {"clk", "rst", "dmem_req_valid", "dmem_req_ready", "dmem_req_addr",
             "dmem_req_wen", "dmem_req_byte_en", "dmem_req_wdata"}
    names, values, scope = {}, {}, []
    with vcd.open() as stream:
        for line in stream:
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "$scope":
                scope.append(fields[2])
            elif fields[0] == "$upscope":
                scope.pop()
            elif fields[0] == "$var" and scope == ["TOP"] and fields[4] in ports:
                names[fields[3]] = fields[4]
            elif fields[0] == "$enddefinitions":
                break
        if set(names.values()) != ports:
            raise ValueError("incomplete top-level VCD signals")
        for line in stream:
            if line.startswith("#"):
                if values and not values["rst"] and not values["clk"] and (
                        values["dmem_req_valid"] and values["dmem_req_ready"]):
                    yield (values["dmem_req_addr"], values["dmem_req_wen"],
                           values["dmem_req_byte_en"], values["dmem_req_wdata"])
            elif line.startswith("b"):
                number, symbol = line[1:].split()
                if symbol in names:
                    values[names[symbol]] = int(number, 2)
            elif line[0] in "01xXzZ" and line[1:].strip() in names:
                values[names[line[1:].strip()]] = int(line[0])


def run(args, store, squash, ready):
    name = f"{'store' if store else 'load'}-{'squashed' if squash else 'live'}-ready{ready}"
    work = args.out / name
    work.mkdir(parents=True, exist_ok=True)
    defines = (["-DSTORE"] if store else []) + (["-DSQUASH"] if squash else [])
    subprocess.run([args.cc, "-march=rv32im_zicsr", "-mabi=ilp32", "-nostdlib",
                    "-Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start",
                    *defines, SOURCE, "-o", "probe.elf"], cwd=work, check=True)
    cmd = [args.sim, "+elf=probe.elf", "+trace=commit.trace", "+vcd=core.vcd",
           "+max-cycles=500", "+core-period-ps=10000", "+imem-response-ps=10000",
           "+imem-interval-ps=10000", "+dmem-response-ps=10000",
           f"+dmem-ready-period={ready}", "+memory-audit=audit.json"]
    with (work / "sim.log").open("w") as log:
        subprocess.run(cmd, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=True)
    log = (work / "sim.log").read_text()
    if "Exit status    : PASS (0)" not in log or "TRAP encountered" in log:
        raise ValueError(f"{name} did not exit cleanly")
    trace = (work / "commit.trace").read_text()
    pc = [int(x, 16) for x in re.findall(r"^core 0: 0x([0-9a-f]+)", trace, re.M)]
    # Fixed-width RV32IM, no relaxation. The branch skips one load or store.
    expected = [0x80000000 + i for i in range(0, 36, 4) if not (squash and i == 20)]
    if pc != expected:
        raise ValueError(f"{name} unexpected retired PCs {pc}")
    bus = list(requests(work / "core.vcd"))
    audit = json.loads((work / "audit.json").read_bytes())
    if len(bus) != audit["dmem_requests"] or not bus or bus[-1] != (EXIT, 1, 15, 0):
        raise ValueError(f"{name} request trace mismatch {bus}")
    accesses = bus[:-1]
    if any(addr != ADDRESS or wen != store or (store and (mask, value) != (15, 17))
           for addr, wen, mask, value in accesses):
        raise ValueError(f"{name} unexpected transaction {accesses}")
    blocked = re.search(r"blocked_load_cycles=(\d+)", log)
    if ready > 1 and not store and not squash and (not blocked or not int(blocked[1])):
        raise ValueError("live load did not exercise backpressure")
    return dict(case=name, retired=pc.count(0x80000014), accepted=len(accesses),
                matches=len(accesses) == int(not squash), elf_sha256=digest(work / "probe.elf"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="riscv-none-elf-gcc")
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "build/soc/mmio-order")
    parser.add_argument("--expect", choices=["safe", "legacy-e"], default="safe")
    args = parser.parse_args()
    args.sim = args.sim.resolve()
    compiler = shutil.which(args.cc)
    if not compiler:
        parser.error(f"compiler not found: {args.cc}")
    args.cc = Path(compiler).absolute()
    cases = [run(args, store, squash, ready) for ready in (1, 4)
             for store in (False, True) for squash in (False, True)]
    violations = [row["case"] for row in cases if not row["matches"]]
    version = subprocess.check_output([args.cc, "-dumpfullversion"], text=True).strip()
    summary = dict(gcc=version, sim_sha256=digest(args.sim), probe_sha256=digest(SOURCE),
                   address=hex(ADDRESS), cases=cases, violations=violations)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    for row in cases:
        print(f"{row['case']:<24} retired={row['retired']} accepted={row['accepted']}")
    if args.expect == "legacy-e":
        if any(row["accepted"] != int(not row["case"].startswith("store-squashed")) for row in cases):
            raise SystemExit("result differs from the E diagnostic")
        print("Reproduced the E limitation. Device ordering is unsafe.")
    elif violations:
        raise SystemExit(f"unsafe device transactions {violations}")


if __name__ == "__main__":
    main()
