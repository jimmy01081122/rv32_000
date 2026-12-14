"""S1 review model. Classify effective addresses before LSU word alignment."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "rtl/soc/s1_map.json"
FRAME_BYTES = 240 * 320 * 2
LINE_BYTES = 32


def require(condition, message):
    if not condition:
        raise ValueError(message)


class AddressMap:
    def __init__(self, spec):
        self.regions = {}
        self.slots = {}
        self.registers = {}
        previous = 0
        for region in spec["regions"]:
            name = region["name"]
            start, end = int(region["base"], 16), int(region["end"], 16)
            require(name not in self.regions and previous <= start < end <= 2**32,
                    f"duplicate, overlapping, unsorted or invalid region {name}")
            require(start % 4096 == end % 4096 == 0, f"unaligned region {name}")
            self.regions[name] = start, end, region["cpu"], region["cache"]
            previous = end

        require(set(self.regions) == {"ROM", "SRAM", "MMIO", "APP", "FRAME", "DATA"},
                "incomplete or unexpected memory region")
        rom, rom_end, *_ = self.regions["ROM"]
        sram, stack, *_ = self.regions["SRAM"]
        page, limit, *_ = self.regions["MMIO"]
        app, app_end, *_ = self.regions["APP"]
        frame, frame_end, *_ = self.regions["FRAME"]
        data, data_end, *_ = self.regions["DATA"]
        require(rom_end - rom == 8192 and stack - sram == 128 * 1024, "on-chip size")
        require(int(spec["stack_top"], 16) == stack, "SRAM stack top")
        pc, trap = int(spec["reset_pc"], 16), int(spec["mtvec"], 16)
        require(pc != trap and all(rom <= a < rom_end and a % 4 == 0 for a in (pc, trap)),
                "invalid ROM entry or trap vector")
        require((page, limit) == (0x40000000, 0x40001000), "outside LSU device page")
        require((app, app_end) == (0x80000000, 0x80100000), "legacy ELF window")
        require(app_end == frame and frame_end == data and data_end - app == 8 * 1024**2,
                "external RAM must be contiguous and 8 MiB")
        require(frame_end - frame == 2 * FRAME_BYTES, "frame reservation")
        require(self.regions["FRAME"][2:] == ("RW", False), "frame permissions/cache")
        require(self.regions["MMIO"][2:] == ("RW", False), "device permissions/cache")

        self.slot_bytes = spec["slot_bytes"]
        require(self.slot_bytes == 256, "expected 256-byte slots")
        for device in spec["devices"]:
            base = page + int(device["offset"], 16)
            name = device["name"]
            require(page + 0x200 <= base < limit and base % self.slot_bytes == 0,
                    f"reserved or invalid slot {name}")
            require(base not in self.slots and name not in self.slots.values(),
                    f"duplicate slot or device {name}")
            self.slots[base] = name
            names = set()
            for reg in device["registers"]:
                offset = int(reg["offset"], 16)
                addr = base + offset
                key = name + "." + reg["name"]
                require(0 <= offset < self.slot_bytes and offset % 4 == 0, f"offset {key}")
                require(addr not in self.registers and key not in names, f"duplicate {key}")
                names.add(key)
                mode, reset = reg["cpu"], reg["reset"]
                require(mode in ("R", "W", "RW"), f"permissions {key}")
                require(reset is None if mode == "W" else 0 <= int(reset, 16) < 2**32,
                        f"reset {key}")
                self.registers[addr] = key, mode, reset

    def axil(self, addr, op, strobe=15):
        """Static AXI4-Lite response. State and write payload checks follow decode."""
        require(op in ("R", "W"), "bad AXI4-Lite direction")
        if addr - addr % self.slot_bytes not in self.slots:
            return "DECERR"
        if addr not in self.registers or op not in self.registers[addr][1]:
            return "SLVERR"
        if op == "W" and strobe != 15:
            return "SLVERR"
        return "OKAY"

    def cpu(self, addr, op, width=4):
        """Return synchronous cause, or None if static permission checks pass."""
        require(op in ("R", "W", "X") and width in (1, 2, 4), "bad access")
        require(op != "X" or width == 4, "RV32 without C")
        fault = {"X": 1, "R": 5, "W": 7}[op]
        if addr % width:
            return fault - 1
        for name, (base, end, mode, _) in self.regions.items():
            if base <= addr and addr + width <= end:
                if op not in mode:
                    return fault
                if name == "MMIO" and (width != 4 or self.axil(addr, op) != "OKAY"):
                    return fault
                return None
        return fault

    def scan_bursts(self, front):
        """Only accept one of the two fixed frame starts."""
        base = self.regions["FRAME"][0]
        require(front in (base, base + FRAME_BYTES), "invalid scanout page")
        return range(front, front + FRAME_BYTES, LINE_BYTES)


def load():
    return AddressMap(json.loads(SOURCE.read_text()))
