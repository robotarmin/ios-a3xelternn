#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract one image from a split iOS dyld shared cache into a standalone Mach-O.

usage: a3xelte-dsc-extract.py MAIN_CACHE IMAGE_PATH OUTPUT

Copies the image's header, load commands and segment bytes (found by VM address in the
main cache and its .NN / .NN.dylddata subcaches) and rewrites segment/section file offsets so readers
that map segments by (vmaddr, fileoff) work. Pointers stay cache addresses; no rebasing,
no symbol or ObjC fixups. The output is an Apple binary: keep it out of git.
"""
import struct, sys
from pathlib import Path


def mappings(path):
    d = path.read_bytes()
    moff, mcnt = struct.unpack_from('<II', d, 0x10)
    return d, [struct.unpack_from('<QQQ', d, moff + i * 32)[:3] for i in range(mcnt)]


def main():
    main_path, image, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    files = [main_path] + sorted(main_path.parent.glob(main_path.name + '.[0-9][0-9]*'))
    caches = [mappings(p) for p in files]
    def read(addr, size):
        # A segment may span adjacent mappings (or subcache files): assemble it piecewise.
        out = bytearray()
        while size:
            for data, maps in caches:
                hit = next(((a, s, fo) for a, s, fo in maps if a <= addr < a + s), None)
                if hit:
                    a, s, fo = hit
                    n = min(size, a + s - addr)
                    out += data[fo + addr - a: fo + addr - a + n]
                    addr += n; size -= n
                    break
            else:
                raise ValueError(f'address {addr:#x} not mapped')
        return bytes(out)
    d = caches[0][0]
    off, cnt = struct.unpack_from('<II', d, 0x1c0)
    if cnt == 0:
        off, cnt = struct.unpack_from('<II', d, 0x18)
    base = None
    for i in range(cnt):
        a, _, _, p, _ = struct.unpack_from('<QQQII', d, off + i * 32)
        if d[p:d.index(b'\0', p)].decode() == image:
            base = a
    if base is None:
        raise SystemExit(f'{image} not in cache')
    hdr = read(base, 32)
    ncmds, sizeofcmds = struct.unpack_from('<II', hdr, 16)
    lc = bytearray(read(base, 32 + sizeofcmds))
    segs, p = [], 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', lc, p)
        if cmd == 0x19:
            segs.append(p)
        p += size
    blob = bytearray()
    cursor = (32 + sizeofcmds + 0x3fff) & ~0x3fff
    chunks = []
    for p in segs:
        name = lc[p + 8:p + 24].rstrip(b'\0')
        vmaddr, vmsize, fileoff, filesize = struct.unpack_from('<QQQQ', lc, p + 24)
        if name == b'__LINKEDIT':
            filesize = 0       # not needed by the readers; skip the shared LINKEDIT
        data = read(vmaddr, filesize) if filesize else b''
        new_off = 0 if name == b'__TEXT' else cursor
        struct.pack_into('<QQ', lc, p + 40, new_off, filesize)
        nsects = struct.unpack_from('<I', lc, p + 64)[0]
        for s in range(nsects):
            sp = p + 72 + s * 80
            saddr, ssize, soff = struct.unpack_from('<QQI', lc, sp + 32)
            if soff:
                struct.pack_into('<I', lc, sp + 48, new_off + (saddr - vmaddr))
        chunks.append((new_off, data))
        if name != b'__TEXT':
            cursor = (cursor + filesize + 0x3fff) & ~0x3fff
    total = max(o + len(c) for o, c in chunks)
    blob = bytearray(max(total, len(lc)))
    for o, c in chunks:
        blob[o:o + len(c)] = c
    blob[0:len(lc)] = lc
    out.write_bytes(bytes(blob))
    print(f'{image}: {len(segs)} segments, {len(blob)} bytes -> {out}')


if __name__ == '__main__':
    main()
