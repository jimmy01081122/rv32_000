"""Check observable FIFO effects, retirement values and forward progress."""
import argparse
import json
from pathlib import Path
import subprocess

OUT = Path("build/soc/mmio-study")
# R pops the FIFO, W appends, M reads ordinary RAM.
SAFE = {
    "SQUASH": ("R", [17]),
    "LIVE": ("RR", [17, 34]),
    "FORWARD": ("WR", [17]),
    "REORDER": ("RR", [17, 34]),
    "RAM": ("M", [0x800002b7]),  # first instruction is lui t0,0x80000
}


def sample(mode, test, timing):
    result = subprocess.run([OUT / mode / "fifo", OUT / (test + ".elf"), timing],
                            check=True, text=True, stdout=subprocess.PIPE, timeout=10)
    return json.loads(result.stdout.splitlines()[-1])


def historical(mode, test, row, passed):
    if mode == "hold" and test in ("LIVE", "SQUASH", "REORDER"):
        return (not row["done"] and row["blocked_tail"] >= 400 and not row["first_ar"]
                and not row["bus"] and not row["loads"] and not row["forwarded"]
                and row["last_retire"] == row["div_retire"])
    if mode == "base" and test in ("SQUASH", "FORWARD", "REORDER"):
        original = {"SQUASH": ("RR", [34], 0), "FORWARD": ("W", [99], 1),
                    "REORDER": ("RR", [34, 17], 0)}
        return row["done"] and (row["bus"], row["loads"], row["forwarded"]) == original[test]
    if test == "RAM":
        return passed and ((row["first_ar"] > row["div_retire"]) if mode == "head"
                           else (0 < row["first_ar"] < row["div_retire"]))
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", action="store_true",
                        help="Require the exact failures and reference behavior of the original study")
    options = parser.parse_args()
    modes = ("base", "hold", "head") if options.study else ("current",)
    target = OUT / ("study.json" if options.study else "safety.json")
    target.unlink(missing_ok=True)
    records, failures = [], []
    for mode in modes:
        for timing in ("fast", "slow"):
            for test, expected in SAFE.items():
                row = sample(mode, test, timing)
                passed = bool(row["done"] and (row["bus"], row["loads"]) == expected
                              and not row["forwarded"])
                if not options.study:
                    # The independent RAM read must still overlap DIVU. FIFO
                    # reads cannot be accepted until the older division retires.
                    if test == "RAM":
                        passed = passed and 0 < row["first_ar"] < row["div_retire"]
                    else:
                        passed = passed and row["first_ar"] > row["div_retire"]
                name = f"{mode}/{timing}/{test}"
                end = {"RAM": 24, "FORWARD": 32}.get(test, 36) if row["done"] else 12
                pcs = [off for off in range(0, end + 4, 4) if test != "SQUASH" or off != 20]
                if row["retired_offsets"] != pcs:
                    raise ValueError(f"{name} unexpected retired PCs: {row['retired_offsets']}")
                print(name, "PASS" if passed else "VIOLATION", row["bus"], row["loads"])
                records.append(dict(name=name, passed=passed, **row))
                if not (historical(mode, test, row, passed) if options.study else passed):
                    failures.append(name)
    target.write_text(json.dumps(records, indent=2) + "\n")
    if failures:
        raise SystemExit(f"Unexpected results: {failures}")
    if options.study:
        print("Study reproduced including the expected failures. This is not device qualification.")


if __name__ == "__main__":
    main()
