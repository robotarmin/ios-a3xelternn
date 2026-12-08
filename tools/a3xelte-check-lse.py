#!/usr/bin/env python3
"""a3xelte-check-lse.py KERNEL - exit 1 if the Mach-O's __TEXT_EXEC holds ARMv8.1 LSE
atomics (CAS*, LD<op>*, ST<op>*, SWP*). The SM-A310F's Cortex-A53 (MIDR 0x410fd033,
ARMv8.0) traps them as undefined instructions (A2 panic, hwlogs/a2-xnu-ram-*).
Matches inside known constant tables in __TEXT_EXEC (DATA_SYMBOLS) are not code.
"""
import bisect
import struct
import sys

DATA_SYMBOLS = {"K256"}  # SHA-256 round constants (libkern crypto)


def main(path):
    b = open(path, "rb").read()
    ncmds = struct.unpack_from("<I", b, 16)[0]
    off, segs, symtab = 32, [], None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", b, off)
        if cmd == 0x19:
            name = b[off + 8:off + 24].rstrip(b"\0").decode()
            segs.append((name, *struct.unpack_from("<4Q", b, off + 24)))
        elif cmd == 2:
            symtab = struct.unpack_from("<4I", b, off + 8)
        off += size
    syms = []
    if symtab:
        so, ns, stro, _ = symtab
        for i in range(ns):
            sx, ty, _, _, val = struct.unpack_from("<IBBHQ", b, so + 16 * i)
            if ty & 0xE == 0xE:
                syms.append((val, b[stro + sx:b.index(b"\0", stro + sx)].decode()))
    syms.sort()
    vals = [v for v, _ in syms]
    bad = 0
    for name, va, _, fo, fs in segs:
        if name != "__TEXT_EXEC":
            continue
        for i, w in enumerate(struct.unpack_from(f"<{fs // 4}I", b, fo)):
            if (w & 0x3F200C00) != 0x38200000 and (w & 0x3FA07C00) != 0x08A07C00:
                continue
            pc = va + 4 * i
            j = bisect.bisect_right(vals, pc) - 1
            sym = syms[j][1].lstrip("_") if j >= 0 else "?"
            if sym in DATA_SYMBOLS:
                continue
            bad += 1
            print(f"LSE {w:#010x} at {pc:#x} in {sym}")
    print(f"{path}: {bad} LSE instruction(s) in kernel code")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
