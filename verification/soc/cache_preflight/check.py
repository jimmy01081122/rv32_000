"""Check native fetch redirects and FENCE.I before introducing caches."""
import argparse
import os
from pathlib import Path
import re
import struct
import subprocess

SOURCES = {"FENCE": "probe.S", "FENCE_I": "probe.S", "REDIRECT": "probe.S"}
EXTRA = {"STATUS": "status.S", "RETURN": "status.S", "PATCH": "refetch.S"}
BASE = 0x80000000
TRACE = re.compile(r"core\s+0:\s+0x([0-9a-f]+)\s+\(0x([0-9a-f]+)\)")


def run(sim, out, case, cycles, expected, interval=1, dmem=1):
    suffix = "" if (interval, dmem) == (1, 1) else f"-i{interval}-d{dmem}"
    stem = out / f"{case}-{cycles}{suffix}"
    trace = stem.with_suffix(".trace")
    trace.unlink(missing_ok=True)
    result = subprocess.run(
        [sim, f"+elf={out / case}.elf", f"+trace={trace}", "+max-cycles=4000",
         "+core-period-ps=10000", f"+imem-response-ps={cycles * 10000}",
         f"+imem-interval-ps={interval * 10000}", f"+dmem-response-ps={dmem * 10000}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15)
    stem.with_suffix(".log").write_text(result.stdout)
    exits = re.findall(r"SIM_EXIT received with code: (-?\d+)", result.stdout)
    retired = [(int(pc, 16), int(word, 16)) for pc, word in TRACE.findall(trace.read_text())]
    # The simulator keeps clocking after SIM_EXIT. Check only through the exit store.
    issues = []
    for i, (pc, word) in enumerate(expected):
        if i >= len(retired):
            issues.append("truncated trace")
            break
        if retired[i] != (pc, word):
            issues.append(f"expected {pc:08x}/{word:08x}, got {retired[i][0]:08x}/{retired[i][1]:08x}")
            break
    if "TRAP encountered" in result.stdout:
        issues.append("unexpected trap")
    if len(exits) != 1 or result.returncode != int(exits[0]):
        issues.append(f"unexpected termination (exits={exits}, rc={result.returncode})")
    elif result.returncode:
        issues.append(f"SIM_EXIT={exits[0]}")
    print(case, str(cycles) + suffix, ", ".join(issues) or "PASS")
    return bool(issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--extended", action="store_true",
                        help="Add CSR, self-modifying code and stalled request checks")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cc = os.environ.get("RISCV_CC", "riscv-none-elf-gcc")
    objcopy = os.environ.get("RISCV_OBJCOPY", "objcopy")
    failed = 0
    total = 0
    cases = {**SOURCES, **EXTRA} if args.extended else SOURCES
    timings = [(i, 1, 1) for i in range(1, 5)]
    if args.extended:
        timings += [(2, 4, 3), (5, 3, 2), (9, 1, 3), (13, 7, 5)]
    for case, source in cases.items():
        elf = args.out / f"{case}.elf"
        binary = elf.with_suffix(".bin")
        subprocess.run([cc, "-march=rv32im_zicsr_zifencei", "-mabi=ilp32", "-nostdlib",
                        "-Wl,--no-relax,-n,-Ttext=0x80000000,-e,_start",
                        f"-D{case}", Path(__file__).with_name(source), "-o", elf], check=True)
        subprocess.run([objcopy, "-I", "elf32-little", "-O", "binary", "-j", ".text", elf, binary], check=True)
        image = binary.read_bytes()
        offsets = list(range(0, len(image) - 64 * 4, 4))  # Exclude drain padding.
        if case == "REDIRECT":
            del offsets[4:12]  # Taken branch skips all eight signature writes.
        expected = [(BASE + off, struct.unpack_from("<I", image, off)[0]) for off in offsets]
        if case == "RETURN":
            # Each MRET targets the instruction after a poison ORI.
            skipped = {pc + 4 for pc, word in expected if word == 0x30200073}
            if len(skipped) != 4 or any((pc, 0x00156513) not in expected for pc in skipped):
                raise ValueError("Unexpected MRET layout")
            expected = [(pc, word) for pc, word in expected if pc not in skipped]
        elif case == "PATCH":
            if expected[-2][1] != 0x00100513:
                raise ValueError("Missing self-modification target")
            expected[-2] = (expected[-2][0], 0x00000513)
        if not expected or expected[-1][1] != 0x00AE2023:  # sw a0, 0(t3)
            raise ValueError(f"Unexpected exit store layout in {elf}")
        for cycles, interval, dmem in timings:
            failed += run(args.sim, args.out, case, cycles, expected, interval, dmem)
            total += 1
    print(f"{failed}/{total} failed")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
