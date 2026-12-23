"""Inject faults into a copy of the raw first-frame stream."""
import unittest
from extract import OUT, extract


class PixelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = (OUT/'counter.bin').read_bytes()
        cls.log = (OUT/'events.log').read_text()

    def corrupt(self, old, new, message):
        self.assertEqual(self.log.count(old), 1)
        with self.assertRaisesRegex(ValueError, message):
            extract(self.log.replace(old, new).splitlines(), self.code)

    def test_register(self):
        self.corrupt('0004f516 issue 4f80 80100000', '0004f516 issue 4f80 80100004', 'AGU')

    def test_mask(self):
        self.corrupt('0004f51a w 11071107 f', '0004f51a w 11071107 c', 'mismatched w')

    def test_dma(self):
        self.corrupt('001908ce beat 11071107', '001908ce beat 11071106', 'RAM to DMA')

    def test_fifo_count_before_concurrent_push(self):
        self.corrupt('001908f7 lcd 00000 00 1f', '001908f7 lcd 00000 00 20', 'FIFO')

    def test_pixel(self):
        self.corrupt('001908f7 lcd 00000 00 1f 1107', '001908f7 lcd 00000 00 1f 1106', 'LCD data')


if __name__ == '__main__':
    unittest.main()
