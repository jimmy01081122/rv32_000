"""Independent checks against the review tables and the existing LSU window."""

import json
import re
import unittest

from address_map import AddressMap, ROOT, SOURCE, load


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load()
        cls.doc = (ROOT / "docs/S1_INTERFACES.md").read_text()

    def test_regions_and_document(self):
        # Check both sides of each interval, including unmapped holes.
        for name, (base, end, mode, cache) in self.model.regions.items():
            row = f"| {name} | `0x{base:08X}` | `0x{end:08X}` | {mode} | {'是' if cache else '否'} |"
            self.assertIn(row, self.doc)
            if name == "MMIO":
                continue
            for op in "RWX":
                for size in ([4] if op == "X" else [1, 2, 4]):
                    expected = None if op in mode else dict(R=5, W=7, X=1)[op]
                    for addr in [base, end - size]:
                        self.assertEqual(self.model.cpu(addr, op, size), expected, (name, op, addr))
        for addr in [0x2000, 0x10000000, 0x10000004, 0x10000008, 0x1ffffffc,
                     0x20020000, 0x3ffffffc, 0x40001000, 0x7ffffffc, 0x80800000, 0xfffffffc]:
            self.assertEqual([self.model.cpu(addr, op) for op in "XRW"], [1, 5, 7])

    def test_register_document(self):
        for addr, (key, mode, reset) in self.model.registers.items():
            initial = f"`{reset}`" if reset else "—"
            self.assertIn(f"| {key} | `0x{addr:08X}` | {mode} | {initial} |", self.doc)
        self.assertEqual(len(self.model.registers), 29)

    def test_boot_profiles(self):
        spec = json.loads(SOURCE.read_text())
        self.assertIn(f'| SoC 提案 | `{spec["reset_pc"]}` | `{spec["mtvec"]}` | '
                      f'`{spec["stack_top"]}` |', self.doc)
        # The old regression build must remain independently bootable.
        params = (ROOT / "rtl/pkg/rv32_ooo_params.sv").read_text()
        csr = (ROOT / "rtl/csr/rv32_ooo_csr.sv").read_text()
        linker = (ROOT / "software/linker/link.ld").read_text()
        self.assertRegex(params, r"RESET_PC\s*=\s*32'h8000_0000;")
        core = (ROOT / "rtl/core/rv32_ooo_core.sv").read_text()
        for key in ("RESET_VECTOR", "TRAP_VECTOR"):
            self.assertIn(key + " = RESET_PC", core)
        self.assertRegex(csr, r"csr_mtvec\s*<=\s*TRAP_VECTOR;")
        self.assertRegex(linker, r"\b_stack_top\s*=\s*0x80100000;")

    def test_incremental_decode(self):
        for enabled in ({"TEST"}, {"TEST", "UART"}):
            spec = json.loads(SOURCE.read_text())
            spec["devices"] = [d for d in spec["devices"] if d["name"] in enabled]
            model = AddressMap(spec)
            for addr, (name, _, _) in self.model.registers.items():
                for op in ("R", "W"):
                    active = name.split(".")[0] in enabled
                    expected = self.model.axil(addr, op) if active else "DECERR"
                    self.assertEqual(model.axil(addr, op), expected, (enabled, name, op))

    def test_device_page(self):
        lsu = (ROOT / "rtl/lsu/rv32_ooo_lsu.sv").read_text()
        page = int(re.search(r"DEVICE_PAGE\s*=\s*20'h([0-9a-fA-F_]+)", lsu)[1], 16) << 12
        self.assertEqual(self.model.regions["MMIO"][:2], (page, page + 4096))
        read = {0x200, 0x204, 0x208, 0x300, 0x308, 0x400, 0x404, 0x500, 0x50c,
                0x600, 0x604, 0x608, 0x60c, 0x700, 0x704, 0x800, 0x808, 0x810}
        write = {0x204, 0x208, 0x304, 0x30c, 0x310, 0x408, 0x40c, 0x504, 0x508,
                 0x600, 0x604, 0x608, 0x60c, 0x704, 0x708, 0x804, 0x80c, 0x814}
        for offset in range(4096):
            addr = page + offset
            no_target = not 0x200 <= offset < 0x900
            bad = "DECERR" if no_target else "SLVERR"
            self.assertEqual(self.model.axil(addr, "R"), "OKAY" if offset in read else bad)
            for mask in range(16):
                valid = offset in write and mask == 15
                self.assertEqual(self.model.axil(addr, "W", mask), "OKAY" if valid else bad)
            if not addr % 4:
                self.assertEqual(self.model.cpu(addr, "X"), 1)
            for op, legal, fault in [("R", read, 5), ("W", write, 7)]:
                for size in [1, 2, 4]:
                    cause = None if size == 4 and offset in legal else fault
                    self.assertEqual(self.model.cpu(addr, op, size), fault - 1 if addr % size else cause)
        for alias in (0x200, page - 0x1000 + 0x200, page + 0x1000 + 0x200, 0xc0000200):
            self.assertEqual(self.model.axil(alias, "R"), "DECERR")

    def test_display(self):
        for start in (0x80100000, 0x80125800):
            bursts = self.model.scan_bursts(start)
            self.assertEqual(len(bursts), 4800)
            for index, addr in enumerate(bursts):
                row, segment = divmod(index, 15)
                self.assertEqual(addr, start + row * 480 + segment * 32)
                self.assertEqual(addr >> 12, (addr + 31) >> 12)
                self.assertLess(addr + 31, start + 153600)
            self.assertEqual(bursts[-1] + 32, start + 153600)
        for addr in (0x800fffe0, 0x80100020, 0x8014b000, 0xffffffe0):
            with self.assertRaises(ValueError):
                self.model.scan_bursts(addr)

    def test_bad_specs(self):
        for path, value in [
            (("regions", 0, "end"), "0x20001000"), (("regions", 2, "end"), "0x40002000"),
            (("regions", 4, "cache"), True), (("regions", 4, "cpu"), "RWX"),
            (("regions", 5, "end"), "0x100001000"), (("stack_top",), "0x80100000"),
            (("mtvec",), "0x80000000"), (("reset_pc",), "0x00000002"),
            (("devices", 1, "offset"), "0x200"), (("devices", 0, "offset"), "0x100"),
            (("devices", 2, "offset"), "0x1000"), (("devices", 1, "registers", 1, "offset"), "0x00"),
            (("devices", 0, "registers", 0, "offset"), "0x02"),
            (("devices", 0, "registers", 0, "offset"), "0x100"),
        ]:
            with self.subTest(path=path, value=value):
                spec = obj = json.loads(SOURCE.read_text())
                for field in path[:-1]:
                    obj = obj[field]
                obj[path[-1]] = value
                with self.assertRaises(ValueError):
                    AddressMap(spec)


if __name__ == "__main__":
    unittest.main()
