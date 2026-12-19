"""Negative controls on copies of a fresh fixed S4 recording."""
import unittest

from extract import OUT, TEXT, Trace, fifo, host_calls, packet


class RecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = (OUT/'rtl.log').read_text()

    def corrupt(self, original, changed):
        self.assertEqual(self.log.count(original), 1)
        return Trace(self.log.replace(original, changed))

    def test_pipe(self):
        log = (OUT/'host.log').read_text()
        self.assertEqual(len(host_calls(log)), 2)
        lines = log.splitlines()
        index, = [i for i, s in enumerate(lines) if 'read(0<' in s and r'\xe4\xbd\xa0' in s]
        lines[index] = lines[index].replace(r'\x5d>', r'\x30\x5d>')
        with self.assertRaisesRegex(ValueError, 'shared pipe'):
            host_calls('\n'.join(lines))

    def test_crc(self):
        tx = Trace(self.log).rows('A', 'tx')
        tx[-2][1] ^= 1
        with self.assertRaisesRegex(ValueError, 'bad CRC'):
            packet(tx, TEXT)

    def test_retired_pc(self):
        trace = self.corrupt('retire 0f92 800003d4', 'retire 0f92 800003d8')
        with self.assertRaisesRegex(ValueError, 'instruction mismatch'):
            trace.access('A', 0x40000804, 0xe4)

    def test_wdata(self):
        trace = self.corrupt('375358 w 000000e4', '375358 w 000000e5')
        with self.assertRaisesRegex(ValueError, 'bad AXI write'):
            trace.access('A', 0x40000804, 0xe4)

    def test_rdata(self):
        trace = self.corrupt('375743 r 800000e4', '375743 r 000000e4')
        with self.assertRaisesRegex(ValueError, 'bad AXI read'):
            trace.access('B', 0x40000808, 0x800000e4)

    def test_count(self):
        trace = self.corrupt('375362 rx e4 05', '375362 rx e4 04')
        with self.assertRaisesRegex(ValueError, 'FIFO count'):
            fifo(trace, 'B', False)


if __name__ == '__main__':
    unittest.main()
