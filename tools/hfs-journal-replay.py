#!/usr/bin/env python3
"""Replay a journaled HFS+/HFSX volume's pending transactions into the image (TN1150).

usage: hfs-journal-replay.py IMAGE [--dry-run]

Linux mounts ignore the HFS+ journal. An image pulled after a crash or watchdog reset can
carry committed but unapplied transactions; modifying it on Linux and then letting XNU
replay the journal at mount would write stale metadata over the changes. This applies
every transaction from journal start to end in order (block list headers checked by their
checksum, killed blocks skipped), then marks the journal empty (start = end).
Block numbers are in units of the journal's device block size (jhdr_size, 512).
"""
import struct
import sys


def cksum(data):
    c = 0
    for b in data:
        c = ((c << 8) ^ (c + b)) & 0xffffffff
    return (~c) & 0xffffffff


def main():
    path = sys.argv[1]
    dry = "--dry-run" in sys.argv[2:]
    f = open(path, "rb" if dry else "r+b")
    f.seek(1024)
    vh = f.read(512)
    sig, _, attr = struct.unpack_from(">2sHI", vh, 0)
    jib = struct.unpack_from(">I", vh, 12)[0]
    bs = struct.unpack_from(">I", vh, 40)[0]
    if sig not in (b"H+", b"HX") or not attr & (1 << 13):
        sys.exit("not a journaled HFS+ volume")
    f.seek(jib * bs)
    ji = f.read(52)
    jflags = struct.unpack_from(">I", ji, 0)[0]
    joff, jsize = struct.unpack_from(">QQ", ji, 36)
    if jflags & 2:                                  # journal on another device
        sys.exit("external journal")
    f.seek(joff)
    jh = bytearray(f.read(512))
    E = "<" if struct.unpack_from("<I", jh, 0)[0] == 0x4a4e4c78 else ">"
    magic, endian, start, end, size, blhdr_size, _, jhdr_size = struct.unpack_from(E + "IIQQQIII", jh, 0)
    if magic != 0x4a4e4c78 or endian != 0x12345678:
        sys.exit("bad journal header")
    print(f"journal {joff:#x}+{size:#x} start {start:#x} end {end:#x} blhdr {blhdr_size} jhdr {jhdr_size}")
    if start == end:
        print("journal empty; nothing to do")
        return

    def jread(off, n):
        out = b""
        while n:
            if off >= size:
                off = jhdr_size + (off - size)
            k = min(n, size - off)
            f.seek(joff + off)
            out += f.read(k)
            off += k
            n -= k
        return out, (jhdr_size + (off - size) if off >= size else off)

    off, txns, blocks = start, 0, 0
    writes = []
    while off != end:
        hdr, after = jread(off, blhdr_size)
        max_blocks, num_blocks, bytes_used, ck = struct.unpack_from(E + "HHII", hdr, 0)
        chk = bytearray(hdr[:32])
        struct.pack_into(E + "I", chk, 8, 0)
        if cksum(chk) != ck:
            sys.exit(f"transaction at {off:#x}: block list header checksum mismatch")
        if bytes_used < blhdr_size or num_blocks < 1 or num_blocks > max_blocks:
            sys.exit(f"transaction at {off:#x}: implausible header")
        pos = after
        for i in range(1, num_blocks):
            bnum, bsize = struct.unpack_from(E + "QI", hdr, 16 + 16 * i)
            data, pos = jread(pos, bsize)
            if bnum != 0xffffffffffffffff:
                writes.append((bnum * jhdr_size, data))
                blocks += 1
        txns += 1
        nxt = off + bytes_used
        off = jhdr_size + (nxt - size) if nxt >= size else nxt
    print(f"{txns} transactions, {blocks} blocks to apply")
    if dry:
        return
    for o, d in writes:                             # later transactions win: apply in order
        f.seek(o)
        f.write(d)
    struct.pack_into(E + "Q", jh, 8, end)           # start = end: journal empty
    struct.pack_into(E + "I", jh, 36, 0)
    struct.pack_into(E + "I", jh, 36, cksum(bytes(jh[:44])))
    f.seek(joff)
    f.write(jh)
    f.flush()
    print("applied; journal marked empty")


if __name__ == "__main__":
    main()
