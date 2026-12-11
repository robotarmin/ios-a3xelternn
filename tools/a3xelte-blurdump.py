#!/usr/bin/env python3
"""Turn A5BLUR/A5BLURD lines (kernel 0443 blur evidence) from a USB or RAM log into PNGs.

usage: a3xelte-blurdump.py LOG OUTDIR
Writes OUTDIR/blur<seq>-p<profile>-slot<i>-<role>.png (BGRA surfaces shown as RGB, plus an
alpha image) and prints per-image statistics (mean colour, alpha, nonzero pixels).
"""
import re, sys, zlib, struct, os

def png(path, w, h, rows):
    raw = b''.join(b'\0' + r for r in rows)
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))

def main():
    log, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    heads, data = {}, {}
    hre = re.compile(r'A5BLUR (\d+) profile=(\d+) slot=(\d+) role=(\w+) surface=(\d+) (\d+)x(\d+) bpr=(\d+) fmt=(\w+)(.*)')
    dre = re.compile(r'A5BLURD (\d+) (\d+) (\d+) (\d+) ([0-9a-f]+)')
    for line in open(log, errors='replace'):
        m = hre.search(line)
        if m:
            seq, prof, slot, role, sid, w, h = m.group(1, 2, 3, 4, 5, 6, 7)
            heads[(int(seq), int(slot))] = (int(prof), role, int(sid), int(w), int(h), 'skipped' in m.group(10))
            continue
        m = dre.search(line)
        if m:
            seq, slot, y, x, hx = m.groups()
            if len(hx) % 2:          # line cut by the USB log; keep the whole bytes
                hx = hx[:-1]
            data.setdefault((int(seq), int(slot)), {})[(int(y), int(x))] = bytes.fromhex(hx)
    for key in sorted(heads):
        prof, role, sid, w, h, skipped = heads[key]
        name = f'blur{key[0]}-p{prof}-slot{key[1]}-{role}'
        if skipped:
            print(f'{name}: surface {sid} {w}x{h} not dumped (too large)')
            continue
        parts = data.get(key, {})
        rows, arows, missing = [], [], 0
        tot = [0, 0, 0, 0]; nz = 0
        for y in range(h):
            row = b''.join(parts.get((y, x), b'') for x in range(0, w * 4, 128))
            if len(row) != w * 4:
                missing += 1; row = row.ljust(w * 4, b'\0')
            rgb = bytearray(); a = bytearray()
            for i in range(w):
                b_, g, r, al = row[4 * i:4 * i + 4]
                rgb += bytes((r, g, b_)); a += bytes((al, al, al))
                tot[0] += r; tot[1] += g; tot[2] += b_; tot[3] += al
                nz += (r | g | b_ | al) != 0
            rows.append(bytes(rgb)); arows.append(bytes(a))
        png(os.path.join(out, name + '.png'), w, h, rows)
        png(os.path.join(out, name + '-alpha.png'), w, h, arows)
        n = w * h
        print(f'{name}: surface {sid} {w}x{h} mean rgba {tot[0]/n:.1f},{tot[1]/n:.1f},{tot[2]/n:.1f},{tot[3]/n:.1f} '
              f'nonzero {nz}/{n} missing rows {missing}')

if __name__ == '__main__':
    main()
