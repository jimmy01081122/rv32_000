"""Extract the one loadable segment used by the S1 bare-metal probes."""
from pathlib import Path
import struct
import sys

path = Path(sys.argv[1])
raw = path.read_bytes()
base = int(sys.argv[2], 0)
entry, phoff = struct.unpack_from("<II", raw, 24)
size, count = struct.unpack_from("<HH", raw, 42)
if raw[:6] != b"\x7fELF\x01\x01" or entry != base or size != 32:
    raise ValueError("expected RV32 little-endian ELF with entry at base")
headers = [struct.unpack_from("<8I", raw, phoff + i * size) for i in range(count)]
(_, offset, va, pa, length, memsz, flags, _), = [h for h in headers if h[0] == 1]
if not (va == pa == base and length == memsz and length and flags & 1
        and offset + length <= len(raw)):
    raise ValueError("expected a single initialized executable segment")
path.with_suffix(".bin").write_bytes(raw[offset:offset + length])
if base:
    import zlib
    payload = raw[offset:offset + length]
    header = struct.pack("<5I", 0x314D5652, base, length, entry, zlib.crc32(payload))
    path.with_suffix(".img").write_bytes(header + payload)
