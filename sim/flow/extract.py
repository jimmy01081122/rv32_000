"""Check and reduce the S4 demo trace. Fail closed on ambiguous correlations."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import re
import zlib

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'build/soc/flow'
TEXT = '你'.encode()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def host_calls(log):
    pattern = re.compile(r'^(\d+)\s+(read|write)\(([01])<([^>]+)>, "([^"]*)", (\d+)\)\s+= (\d+)$', re.M)
    def unhex(x):
        return bytes.fromhex(x.replace('\\x', ''))
    found = []
    for pid, name, fd, dest, data, size, n in pattern.findall(log):
        if unhex(data) != b'A ' + TEXT + b'\n':
            continue
        pipe = unhex(dest)
        require(pipe.startswith(b'pipe:[') and int(n) == 6, 'pipe payload truncated')
        found.append((pid, pipe, name, int(fd), int(size), int(n)))
    require(len(found) == 2 and found[0][0] != found[1][0] and found[0][1] == found[1][1]
            and [r[2:4] for r in found] == [('write', 1), ('read', 0)], 'expected a single shared pipe')
    return [r[2:] for r in found]


def packet(tx, payload):
    wire = bytes(row[1] for row in tx)
    require(wire[:1] == wire[-1:] == b'\xc0', 'missing delimiter')
    body = wire[1:-1].replace(b'\xdb\xdc', b'\xc0').replace(b'\xdb\xdd', b'\xdb')
    require(body[:-4] == bytes([17 if payload else 18, 1,0,0,0, 1,0,0,0, len(payload)]) + payload,
            'bad type, session, sequence or text')
    require(zlib.crc32(body[:-4]) == int.from_bytes(body[-4:], 'little'), 'bad CRC')
    return wire.hex(' ').upper()


class Trace:
    def __init__(self, log):
        self.records = []
        for line in log.splitlines():
            if line.startswith('@ '):
                _, scope, clk, op, *args = line.split()
                self.records.append((scope.split('.')[0], int(clk), op, [int(x, 16) for x in args]))
        self.code = (OUT/'symbols.bin').read_bytes()
        self.lines = {}
        for file, line, addr in re.findall(r'^(\S+\.[cSh])\s+(\d+)\s+0x([\da-f]+)',
                                          (OUT/'code.txt').read_text(), re.M):
            self.lines[int(addr, 16)] = Path(file).name, int(line)
        self.symbol = {}
        for line in (OUT/'nm.txt').read_text().splitlines():
            addr, *_, name = line.split()
            self.symbol[name] = int(addr, 16)

    def rows(self, board, name, start=0, end=2**32):
        return [[t, *v] for node, t, op, v in self.records
                if node == board and op == name and start <= t <= end]

    def source(self, pc):
        file, num = self.lines[max(a for a in self.lines if a <= pc)]
        path, = (ROOT/'software/soc').glob('s[34]/' + file)
        return [file, num, path.read_text().splitlines()[num-1].strip()]

    def function(self, board, name):
        pc = self.symbol[name]
        return next(r[0] for r in self.rows(board, 'retire') if r[2] == pc)

    def instruction(self, board, tag, at):
        # Sequence numbers wrap. Bracket by board and latest allocation, then
        # insist on one issue/AGU and a matching retirement before reuse.
        alloc = [r for r in self.rows(board, 'alloc') if r[1] == tag]
        a = max(r for r in alloc if r[0] <= at)
        stop = min((r[0] for r in alloc if r[0] > at), default=2**32) - 1
        def stage(op):
            row, = [r for r in self.rows(board, op, a[0], stop) if r[1] == tag]
            return row
        issue, agu, ret = map(stage, ['issue','agu','retire'])
        pc, insn = a[2:4]
        off = pc - 0x80000000
        require(a[0] < issue[0] < agu[0] <= at <= ret[0] and ret[2:4] == a[2:4]
                and insn == int.from_bytes(self.code[off:off+4], 'little'), 'instruction mismatch')
        store = insn & 127 == 35
        imm = ((insn >> 25) << 5 | (insn >> 7 & 31)) if store else insn >> 20
        if imm >= 2048:
            imm -= 4096
        addr = agu[2]
        require((issue[2]+imm) & 0xffffffff == addr, 'effective address mismatch')
        data_reg = (insn >> (20 if store else 7)) & 31
        op = {0x2023:'sw', 0x23:'sb', 0x2003:'lw'}[insn & 0x707f]
        return dict(pc=pc, insn=insn, src=self.source(pc), tag=tag, phys=a[4:6],
                    count=a[6], base=issue[2], addr=addr, value=issue[3] if store else ret[4],
                    asm=f'{op} x{data_reg}, {imm}(x{insn >> 15 & 31})',
                    alloc=a[0], issue=issue[0], agu=agu[0], retire=ret[0])

    def access(self, board, addr, val, index=0):
        def matches(r):
            return r[2] == addr and (not r[3] or r[4] == val)
        candidates = [r for r in self.rows(board,'mmio') if matches(r)]
        matches_data = []
        for t, tag, _, wr, _ in candidates:
            # Exactly one native transaction can be outstanding.
            rsp = self.rows(board, 'rsp', t)[0]
            if wr or rsp[1] == val:
                matches_data.append((t, tag, wr, rsp))
        t, tag, wr, rsp = matches_data[index]
        inst = self.instruction(board, tag, t)
        require(inst['addr'] == addr and inst['value'] == val and not rsp[2]
                and inst['asm'].startswith('sw ' if wr else 'lw ')
                and rsp[0] <= inst['retire'], 'bad MMIO payload')
        def one(op):
            row, = self.rows(board, op, t, rsp[0])
            return row
        dev = one('dev')
        require(dev[1:3] == [addr,wr], 'bad device')
        if wr:
            aw, w, b = map(one, ['aw','w','b'])
            require(aw[1] == addr and w[1:] == [val,15] and dev[3] == val and b[1] == 0 and
                    t < aw[0] == w[0] < dev[0] < b[0] < rsp[0], 'bad AXI write')
            inst.update(aw=aw[0], w=w[0], b=b[0], countBefore=dev[4])
        else:
            ar, r = map(one, ['ar','r'])
            require(ar[1] == addr and r[1:] == [val,0] and
                    t < ar[0] == dev[0] < r[0] < rsp[0], 'bad AXI read')
            inst.update(ar=ar[0], r=r[0], countBefore=dev[5])
        inst.update(req=t, dev=dev[0], rsp=rsp[0])
        return inst


def fifo(tr, board, tx):
    """Replay the DATA frame at the RTL FIFO boundary. Counts are pre-edge."""
    changes = defaultdict(dict)
    for t, data, count in tr.rows(board, 'tx' if tx else 'rx'):
        changes[t]['link'] = (data, count)
    for t, addr, wr, data, nt, nr in tr.rows(board, 'dev'):
        if wr and addr == (0x40000804 if tx else 0x4000080c):
            changes[t]['cpu'] = (data, nt if tx else nr)
    queue, history = [], []
    for t, events in sorted(changes.items()):
        require(all(count == len(queue) for _, count in events.values()), 'FIFO count mismatch')
        take, put = ('link', 'cpu') if tx else ('cpu', 'link')
        if take in events:
            require(queue and events[take][0] == (queue[0] if tx else 1), 'FIFO pop mismatch')
            queue.pop(0)
        if put in events:
            require(len(queue) < 16, 'FIFO overflow')
            queue.append(events[put][0])
        history.append([t, queue.copy()])
    require(not queue, 'FIFO not drained')
    return history


def collect():
    log = (OUT/'rtl.log').read_text()
    require(log.endswith('B received 你\n'), 'missing host receipt')
    tr = Trace(log)
    pair = {}
    for side, other, payload in [('A','B',TEXT),('B','A',b'')]:
        tx, rx = tr.rows(side,'tx'), tr.rows(other,'rx')
        require([r[1] for r in tx] == [r[1] for r in rx] and
                all(a[0] < b[0] for a,b in zip(tx,rx)), 'wire mismatch')
        pair[side] = dict(tx=tx, rx=rx, wire=packet(tx,payload))
    queues = dict(A=fifo(tr, 'A', True), B=fifo(tr, 'B', False))
    keys = tr.rows('A','key')
    require(bytes(k[1] for k in keys) == TEXT+b'\n', 'key injection')
    ua, ub = tr.rows('A','uart'), tr.rows('B','uart')
    require(bytes(x[1] for x in ua) == b'T\nA\n' and
            bytes(x[1] for x in ub) == b'R'+TEXT+b'\n', 'bad UART')
    trap = tr.rows('A','trap')[0]
    require(trap[1] == 0x8000000b and trap[3] == tr.symbol['trap_entry'], 'unexpected trap')
    miss = tr.rows('A','imiss',trap[0])[0]
    burst = tr.rows('A','burst',miss[0])[0]
    require(miss[1] & ~31 == burst[1] and burst[2] == 7, 'missing instruction fill')
    lanes = []
    for i, byte in enumerate(TEXT):
        t, tag, _ = next(r for r in tr.rows('A','agu') if r[2] == tr.symbol['draft']+i)
        draft = tr.instruction('A',tag,t)
        require(draft['value'] & 255 == byte and draft['asm'].startswith('sb '), 'bad draft')
        head = tr.access('A',0x40000404,0x90000000 | byte)
        tx = tr.access('A',0x40000804,byte)
        rx = tr.access('B',0x40000808,0x80000000 | byte)
        pop = tr.access('B',0x4000080c,1,11+i)
        uart = tr.access('B',0x40000304,byte)
        sent, got = pair['A']['tx'][11+i], pair['A']['rx'][11+i]
        require(sent[1] == got[1] == byte and keys[i][0] < head['r'] < t < tx['alloc']
                and tx['dev'] < sent[0] < got[0] < rx['dev'] < pop['dev'] < uart['dev'] < ub[i+1][0],
                'byte order')
        require([e for e in queues['B'] if e[0] <= rx['dev']][-1][1][0] == byte, 'bad RX head')
        lanes.append(dict(byte=byte,key=keys[i],head=head,draft=draft,write=tx,
                          sent=sent,got=got,read=rx,pop=pop,uart=uart,output=ub[i+1][0]))
    return dict(host=host_calls((OUT/'host.log').read_text()), trap=trap, miss=miss, burst=burst,
                lanes=lanes, queues=queues, send=tr.function('A','transport_send'), crcA=tr.function('A','crc32'),
                crcB=tr.function('B','crc32'), ack=ua[-2][0], packets=pair,
                image=hashlib.sha256((OUT/'chat.img').read_bytes()).hexdigest())


if __name__ == '__main__':
    data = collect()
    (OUT/'trace.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
    print('PASS Linux pipe, input, instruction, MMIO, DATA, UART, ACK')
