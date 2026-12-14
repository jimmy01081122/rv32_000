"""Emit matching SystemVerilog and assembler constants from the S1 map."""
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
spec = json.loads((root / "rtl/soc/s1_map.json").read_text())
args = argparse.ArgumentParser()
args.add_argument("output", type=Path)
out = args.parse_args().output
out.mkdir(parents=True, exist_ok=True)
values = {key.upper(): int(spec[key], 16) for key in ("reset_pc", "mtvec", "stack_top")}
for region in spec["regions"]:
    for field in ("base", "end"):
        values[region["name"] + "_" + field.upper()] = int(region[field], 16)
for device in spec["devices"]:
    name = device["name"]
    base = values["MMIO_BASE"] + int(device["offset"], 16)
    values[name + "_BASE"] = base
    for reg in device["registers"]:
        key = name + "_" + reg["name"]
        values[key] = base + int(reg["offset"], 16)
        if reg["reset"]:
            values[key + "_RESET"] = int(reg["reset"], 16)
with (out / "s1.svh").open("w") as sv, (out / "s1.h").open("w") as hdr:
    for key, value in values.items():
        sv.write(f"localparam logic [31:0] S1_{key} = 32'h{value:08x};\n")
        hdr.write(f"#define S1_{key} 0x{value:08x}\n")
