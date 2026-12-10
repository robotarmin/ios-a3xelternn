#!/usr/bin/env python3
"""Swap the kernel inside a Samsung (Android v0 + dt) boot image, keeping ramdisk, dt and header
fields. Usage: repack-twrp-kernel.py <twrp.img> <Image.gz or Image> <out.img> [extra cmdline]"""
import hashlib, struct, sys
src, kern, out = sys.argv[1:4]
extra = sys.argv[4].encode() if len(sys.argv) > 4 else b''
d = open(src, 'rb').read()
h = list(struct.unpack_from('<8s10I16s512s32s', d))
page = h[8]
al = lambda n: (n + page - 1) // page * page
ks, rs, ss, ds = h[1], h[3], h[5], h[9]
o = page
ramdisk = d[o + al(ks): o + al(ks) + rs]
o2 = o + al(ks) + al(rs) + al(ss)
dt = d[o2: o2 + ds]
k = open(kern, 'rb').read()
h[1] = len(k)
if extra:
    cmd = h[12].rstrip(b'\0') + b' ' + extra
    assert len(cmd) < 512
    h[12] = cmd
sha = hashlib.sha1()
for blob in (k, ramdisk, b'', dt):
    sha.update(blob); sha.update(struct.pack('<I', len(blob)))
h[13] = sha.digest() + b'\0' * 12
pad = lambda b: b + b'\0' * (al(len(b)) - len(b))
img = pad(struct.pack('<8s10I16s512s32s', *h)) + pad(k) + pad(ramdisk) + pad(dt)
open(out, 'wb').write(img + b'SEANDROIDENFORCE')
print(out, len(img), 'kernel', len(k), 'ramdisk', len(ramdisk), 'dt', len(dt))
