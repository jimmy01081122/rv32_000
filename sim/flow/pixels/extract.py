"""Validate a complete S2 store -> memory -> DMA -> pixel recording."""
from pathlib import Path
from hashlib import sha256
import gzip
import json
import zlib

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'build/soc/pixels'
REFERENCE = json.loads((ROOT/'verification/soc/s2/results.json').read_text())
FRAME, SUBMIT = 0x80100000, 0x40000504
N = 240 * 320


def check(ok, label):
    if not ok:
        raise ValueError(label)


def columns(rows):
    # Delta coding per column keeps cycles and repeated addresses compact.
    out = {}
    for k in rows[0]:
        values = [row[k] for row in rows]
        out[k] = [v - prev for v, prev in zip(values, [0] + values)]
    return out


def verify_store(q, code):
    op = q['insn']
    pc = q['pc'] - 0x80000000
    check(0 <= pc <= len(code)-4 and int.from_bytes(code[pc:pc+4], 'little') == op,
          'instruction word')
    check(op & 0x707f in (0x1023, 0x2023), 'store opcode')
    imm = (op >> 25 << 5) | (op >> 7 & 31)
    addr = (q['base'] + (imm ^ 2048) - 2048) & 0xffffffff
    size = 1 << (op >> 12 & 7)
    lane = addr & 3
    check(addr == q['addr'] and addr % size == 0 and (addr & ~3) == q['bus'], 'AGU')
    check(q['mask'] == ((1 << size)-1) << lane and
          q['data'] == ((q['value'] & ((1 << (8*size))-1)) << (8*lane)), 'byte lanes')
    check(q['alloc'] < q['issue'] < q['agu'] <= q['req'] < min(q['aw'], q['w'])
          and max(q['aw'], q['w']) < q['b'] <= q['retire'], 'store timing')


def extract(lines, code):
    stores, pending, bursts, beats, pixels = [], {}, [], [], []
    mem, seen = bytearray(N*2), bytearray(N*2)
    current = submit = None
    now = 0
    for line in lines:
        stamp, op, *fields = line.split()
        t = int(stamp, 16)
        check(t >= now, 'cycle order')
        now = t
        a = [int(x, 16) for x in fields]
        tag = a[0]
        if op == 'alloc':
            pending[tag] = dict(tag=tag, alloc=t, pc=a[1], insn=a[2])
        elif op == 'issue':
            pending[tag].update(issue=t, base=a[1], value=a[2])
        elif op == 'agu':
            pending[tag].update(agu=t, addr=a[1])
        elif op == 'req':
            check(current is None and submit is None, 'unexpected store')
            current = pending[tag]
            current.update(req=t, bus=a[1], data=a[2], mask=a[3])
        elif op in ('aw', 'w', 'b', 'io_aw', 'io_w', 'io_b', 'dev'):
            q = current
            io = q['bus'] == SUBMIT
            channel = op.removeprefix('io_')
            check(io == (op.startswith('io_') or op == 'dev') and channel not in q, 'bus')
            expected = dict(aw=[q['bus']], w=[q['data'], q['mask']], b=[0], dev=[SUBMIT, 0])
            check(a == expected[channel], 'mismatched '+channel)
            q[channel] = t
        elif op == 'retire':
            q = pending.pop(tag)
            check(a[1:] == [q['pc'], q['insn']], 'retirement')
            if q is not current:  # stack stores use internal SRAM
                check(0x20000000 <= q['addr'] < 0x20020000, 'missing bus transaction')
                continue
            q['retire'] = t
            verify_store(q, code)
            if q['bus'] == SUBMIT:
                check(q['data'] == 0 and max(q['aw'], q['w']) < q['dev'] < q['b'], 'page flip')
                submit = q
            else:
                offset = q['bus'] - FRAME
                check(0 <= offset <= len(mem)-4, 'store outside first frame')
                for i in range(4):
                    if (q['mask'] >> i) & 1:
                        mem[offset+i] = (q['data'] >> (8*i)) & 255
                        seen[offset+i] = 1
                stores.append(q)
            current = None
        elif op == 'grant':
            check(tag == FRAME + 32*len(bursts) and len(beats) == 8*len(bursts), 'DMA address')
            bursts.append(dict(grant=t))
        elif op == 'ar':
            check(a == [FRAME + 32*(len(bursts)-1), 7] and 'ar' not in bursts[-1]
                  and bursts[-1]['grant'] < t, 'DMA AR')
            bursts[-1]['ar'] = t
        elif op == 'beat':
            n = len(beats)
            check(len(bursts) == n//8+1 and bursts[-1]['ar'] < t and
                  a[1:] == [n % 120, int(n % 8 == 7), 0], 'DMA beat')
            check(tag == int.from_bytes(mem[n*4:n*4+4], 'little'), 'RAM to DMA')
            beats.append(dict(t=t, word=tag))
        elif op == 'lcd':
            i = len(pixels)
            # The count is sampled before the edge, even on a concurrent push.
            queued = len(beats) - int(beats[-1]['t'] == t) - i//2
            check(a[:3] == [i, i//2 % 120, queued] and 0 < a[2] <= 120, 'FIFO')
            b = beats[i//2]
            check(b['t'] < t and a[3] == (b['word'] >> (16*(i%2))) & 65535, 'LCD data')
            pixels.append(dict(t=t, count=a[2]))
        else:
            raise ValueError(op)
    check(current is None and all(seen) and len(pixels) == N and len(beats) == N//2
          and len(bursts) == N//16 and stores[-1]['retire'] < submit['dev'] < bursts[0]['grant'],
          'incomplete frame')
    crc = f'{zlib.crc32(mem):08X}'
    check(crc == REFERENCE['frame_crc32'][0], 'S2 CRC')
    return dict(stores=columns(stores), bursts=columns(bursts), beats=columns(beats),
                pixels=columns(pixels), submit=submit, crc=crc, sha256=sha256(mem).hexdigest())


if __name__ == '__main__':
    for name in ('boot.bin', 'counter.img'):
        check(sha256((OUT/name).read_bytes()).hexdigest() == REFERENCE['sha256'][name], name)
    code = (OUT/'counter.bin').read_bytes()
    check((OUT/'counter.img').read_bytes()[20:] == code, 'image')
    with (OUT/'events.log').open() as log:
        data = extract(log, code)
    with (OUT/'frame.json.gz').open('wb') as f:
        with gzip.GzipFile(filename='', fileobj=f, mode='wb', mtime=0) as z:
            z.write(json.dumps(data, separators=(',', ':'), sort_keys=True).encode())
    print('PASS', len(data['stores']['pc']), 'stores, 4800 bursts, 76800 pixels, CRC', data['crc'])
