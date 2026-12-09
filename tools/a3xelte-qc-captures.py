#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regenerate the A5 QuartzCore pipeline captures (0185/0186/0187/0204) without a phone.

The captures record which function constants QuartzCore passes when it specializes
fixed_frag_lph_cph / fixed_vert_lph_spc. Names and Metal types come from the stock
QuartzCore default.metallib reflection (CNST tags); values come from the donor reviews.
Each output is only written when its SHA-256 equals the pin in
userland/a5xelte-air-translation/generic/compile_0185.py / compile_0205.py, so a written
file is byte-identical to the A5's private capture. Our phone runs the same iOS 16.7.16
(20H392) with a byte-identical metallib (sha256 11c74cc4...).
Outputs are generated data: keep them out of git.

usage: a3xelte-qc-captures.py QUARTZCORE_DEFAULT_METALLIB OUTPUT_DIR
"""
import hashlib, json, struct, sys
from pathlib import Path

def tags(d,p,end):
    while p<end:
        t=d[p:p+4]
        if t==b'ENDT':return
        ln=struct.unpack_from('<H',d,p+4)[0]; yield t,d[p+6:p+6+ln]; p+=6+ln
def functions(path):
    d=open(path,'rb').read()
    assert d[:4]==b'MTLB'
    fl_off,fl_sz,pub_off,pub_sz,prv_off,prv_sz,bc_off,bc_sz=struct.unpack_from('<8Q',d,0x18)
    n=struct.unpack_from('<I',d,fl_off)[0]; p=fl_off+4; out={}
    for _ in range(n):
        sz=struct.unpack_from('<I',d,p)[0]; name=None; offt=None
        for t,v in tags(d,p+4,p+sz):
            if t==b'NAME':name=v.rstrip(b'\0').decode()
            if t==b'OFFT':offt=struct.unpack_from('<3Q',v)
        consts=[]
        for base in (pub_off,prv_off):
            q=base+(offt[0] if base==pub_off else offt[1]); msz=struct.unpack_from('<I',d,q)[0]
            for t,v in tags(d,q+4,q+4+msz):
                if t==b'CNST':
                    c=struct.unpack_from('<H',v,0)[0]; r=2
                    for _ in range(c):
                        z=v.index(b'\0',r); consts.append((v[r:z].decode(),v[z+1],struct.unpack_from('<H',v,z+2)[0],v[z+4])); r=z+5
        out[name]=consts; p+=sz
    return out

BASE = {'fc_attachment_count': 1, 'fc_blend_function': 54, 'fc_framebuffer_fetch': 1}
N603 = dict(BASE, fc_has_image_0A=1, fc_has_lod_bias=1, fc_image_count=1, fc_plane_count0=1,
            fc_texcoord_count0=1, fc_texture_function=1)
JOBS = {  # name: (pin, function, table, nonzero, fields, extra top-level fields)
    '0185-600.json': ('e2f809f528beff1876b1bdfbb4305fd750fd70fc587d804bb7bc071417bc21f1',
                      'fixed_frag_lpf_cpf', 'fixed_frag_lph_cph', BASE, ('type', 'raw', 'values'), {}),
    '0186-601.json': ('3b2325f832c093b38b2ea1fdfe153509669c99b3bc3134cbe5d14255e5a17bf8',
                      'fixed_frag_lph_cph', 'fixed_frag_lph_cph', BASE, ('type', 'raw', 'values'), {}),
    '0187-vertex.json': ('4a22ff76f6f39a50069498ca7a81e2a34a15b693f610ab70ec15f2d82164eb13',
                         'fixed_vert_lph_spc', 'fixed_vert_lph_spc', {}, ('type', 'bytes', 'raw', 'values'),
                         {'indexed_count': 0, 'truncated': False}),
    '0204-606.json': ('62ebc426598d321a24bdb42b145a76a06449f491b971b2bf46ed38a32796f4bb',
                      'fixed_frag_lph_cph', 'fixed_frag_lph_cph',
                      dict(N603, fc_coord_function0=5, fc_image_function0=0x11), ('type', 'bytes', 'raw'),
                      {'indexed_constants': []}),
}


def main():
    funcs = functions(sys.argv[1])
    out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    for name, (pin, fn, table, nz, fields, extra) in JOBS.items():
        constants = {}
        for n, t, _, _ in sorted(funcs[table]):
            w = 3 if t == 51 else 1
            raw = bytes([nz.get(n, 0)] if w == 1 else [0, 0, 0])
            full = {'type': t, 'bytes': w, 'raw': raw.hex(), 'values': list(raw)}
            constants[n] = {k: full[k] for k in fields}
        text = json.dumps({'function': fn, 'constants': constants, **extra}, indent=2) + '\n'
        ok = hashlib.sha256(text.encode()).hexdigest() == pin
        print(name, 'matches the A5 pin' if ok else 'DIFFERS from the A5 pin (not written)')
        if ok:
            (out / name).write_text(text)


if __name__ == '__main__':
    main()
