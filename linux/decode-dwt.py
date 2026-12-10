#!/usr/bin/env python3
"""Decode a DWT register trace (dw_mmc on 0x13550000) into SDIO-level steps.
Usage: decode-dwt.py kmsg.txt > steps.txt"""
import re, sys
R = {0x000:'CTRL',0x004:'PWREN',0x008:'CLKDIV',0x00c:'CLKSRC',0x010:'CLKENA',0x014:'TMOUT',
     0x018:'CTYPE',0x01c:'BLKSIZ',0x020:'BYTCNT',0x024:'INTMASK',0x028:'CMDARG',0x02c:'CMD',
     0x04c:'FIFOTH',0x074:'UHS',0x078:'RST_N',0x080:'BMOD',0x088:'DBADDR',0x0a8:'CLKSEL',
     0x084:'PLDMND',0x08c:'IDSTS',0x090:'IDINTEN',0x098:'DSCADDR'}
line = re.compile(r'\[\s*([\d.]+)\].*DWT (\d+) ([RW]) ([0-9a-f]{3}) ([0-9a-f]{8})')
arg = None; st = {}; blk = byt = 0; t0 = None
def cmd52(a):
    w = a >> 31; fn = (a >> 28) & 7; addr = (a >> 9) & 0x1ffff
    return f"CMD52 {'W' if w else 'R'} f{fn} {addr:#07x}" + (f" = {a & 0xff:#04x}" if w else '')
def cmd53(a, dma):
    w = a >> 31; fn = (a >> 28) & 7; bm = (a >> 27) & 1; inc = (a >> 26) & 1
    addr = (a >> 9) & 0x1ffff; cnt = a & 0x1ff
    size = f"{cnt or 512} blk x {blk}" if bm else f"{cnt or 512} B"
    return f"CMD53 {'W' if w else 'R'} f{fn} {addr:#07x} {size} {'inc' if inc else 'fix'} {'DMA' if dma else 'PIO'}"
for l in open(sys.argv[1], errors='replace'):
    m = line.search(l)
    if not m:
        continue
    ts, seq, rw, off, val = float(m[1]), int(m[2]), m[3], int(m[4], 16), int(m[5], 16)
    t0 = t0 if t0 is not None else ts
    if rw != 'W':
        continue
    name = R.get(off, f'{off:#05x}')
    if name == 'CMDARG':
        arg = val; continue
    if name == 'BLKSIZ': blk = val
    if name == 'BYTCNT': byt = val
    if name == 'CMD':
        if val & (1 << 21):            # clock update only
            continue
        idx = val & 0x3f
        dma = bool(st.get('CTRL', 0) & (1 << 25))
        if idx == 52: s = cmd52(arg)
        elif idx == 53: s = cmd53(arg, dma)
        else: s = f"CMD{idx} arg {arg:#010x}"
        print(f"{ts - t0:9.4f} {s}  [cmd {val:#010x}]")
        continue
    if name in ('CLKDIV', 'CLKSEL', 'CTYPE', 'UHS', 'FIFOTH', 'CLKENA', 'PWREN', 'RST_N', 'TMOUT') or \
            (name in ('CTRL', 'BMOD') and st.get(name) != val):
        if st.get(name) != val:
            print(f"{ts - t0:9.4f}   {name} = {val:#x}")
    st[name] = val
