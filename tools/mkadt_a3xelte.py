#!/usr/bin/env python3
"""Build the entry-only a3xelte (SM-A310F) ADT for milestone A2.

Starts from tools/mkadt_a5xelte.py (same Exynos 7580 SoC, D211AP identity) and
changes what differs on the SM-A310F (docs/a3xelte-hardware.md):
  * dram-base 0x68000000, dram-size 0x28000000 (640 MiB): plain System RAM between
    S-Boot's framebuffer (0x67000000 + 3.5 MiB) and the modem carve-out at 0x90000000
    (section 2); needs kernel patch 0305 (shared L1 slot with the early fb mapping).
    Hardware-verified: hwlogs/a4-root-20261208-233540 (151842 free pages).
    A2-A3 used 0x80000000 + 256 MiB. --dram BASE:SIZE overrides.
  * four Cortex-A53 cores, MPIDR 0..3, cluster 0 only (section 1, QDTSI:96-145).
  * 720x1280 display and early framebuffer, stride 2880 (section 10); display-scale 2.
  * no gpu node (the A5 stage-1 G3D nub; GPU power is out of scope, rule 4).
The `a5xelte-fbcon` / `a5xelte-emmc` node names stay: the kernel looks them up
by those names (pexpert/arm/pe_serial.c). The eMMC node is inert unless the
command line asks for emmcprobe/emmcroot (A3+); writes need A4=1 in the packer.
"""
import argparse
from pathlib import Path

import adt
import mkadt
from mkadt_a5xelte import build as build_a5, child, set_prop

DRAM_BASE = 0x68000000
DRAM_SIZE = 0x28000000
WIDTH, HEIGHT = 720, 1280
STRIDE = WIDTH * 4
FB_BASE = 0x67000000


def build():
    root = build_a5()
    # IONameMatch checks every compatible entry: the kernel's platform expert and
    # display drivers match the A5 names (iokit/KernelConfigTables.cpp).
    set_prop(root, 'compatible', mkadt.cstr('samsung,a3xelte') + mkadt.cstr('samsung,a5xelte') +
             mkadt.cstr('samsung,exynos7580') + mkadt.cstr('AppleARM'))
    chosen = child(root, 'chosen')
    set_prop(chosen, 'dram-base', mkadt.u64(DRAM_BASE))
    set_prop(chosen, 'dram-size', mkadt.u64(DRAM_SIZE))
    set_prop(chosen, 'firmware-version', mkadt.cstr('a3xelte-entry'))
    set_prop(chosen, 'system-firmware-version', mkadt.cstr('a3xelte-entry'))
    # MobileGestalt screen scale (tools/mkadt.py sets 3 for 1080-wide panels):
    # 720x1280 @2x = 360x640 points, the same layout the A5 got at 1080x1920 @3x.
    set_prop(chosen, 'display-scale', mkadt.u32(2))
    cpus = child(root, 'cpus')
    keep = {mkadt.cstr(f'cpu{i}') for i in range(4)}
    cpus.children = [n for n in cpus.children if n.prop('name') in keep]
    arm_io = child(root, 'arm-io')
    arm_io.children = [n for n in arm_io.children if n.prop('name') != mkadt.cstr('gpu')]
    disp0 = child(arm_io, 'disp0')
    set_prop(disp0, 'compatible', mkadt.cstr('samsung,a3xelte-display') +
             mkadt.cstr('samsung,a5xelte-display'))
    set_prop(disp0, 'canvas-width', mkadt.u32(WIDTH))
    set_prop(disp0, 'canvas-height', mkadt.u32(HEIGHT))
    fbcon = child(root, 'a5xelte-fbcon')
    set_prop(fbcon, 'reg', mkadt.u64(FB_BASE, WIDTH * HEIGHT * 4))
    set_prop(fbcon, 'width', mkadt.u32(WIDTH))
    set_prop(fbcon, 'height', mkadt.u32(HEIGHT))
    set_prop(fbcon, 'stride', mkadt.u32(STRIDE))
    return root


def check(root):
    """Re-read the values the loader and kernel depend on."""
    chosen = child(root, 'chosen')
    assert chosen.prop('dram-base') == mkadt.u64(DRAM_BASE)
    assert chosen.prop('dram-size') == mkadt.u64(DRAM_SIZE)
    assert chosen.prop('display-scale') == mkadt.u32(2)
    cpus = child(root, 'cpus')
    regs = sorted(int.from_bytes(n.prop('reg'), 'little') for n in cpus.children)
    assert regs == [0, 1, 2, 3], regs
    arm_io = child(root, 'arm-io')
    names = {n.prop('name') for n in arm_io.children}
    assert mkadt.cstr('gpu') not in names and mkadt.cstr('gic') in names
    assert child(root, 'a5xelte-fbcon').prop('stride') == mkadt.u32(STRIDE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--dram', help='BASE:SIZE (hex) instead of the default window')
    args = parser.parse_args()
    if args.dram:
        DRAM_BASE, DRAM_SIZE = (int(x, 16) for x in args.dram.split(':'))
    root = build()
    check(root)
    blob = adt.serialize(root)
    args.output.write_bytes(blob)
    print(f'{args.output}: {len(blob)} bytes; 4 CPUs, RAM {DRAM_BASE:#x}+{DRAM_SIZE:#x}, '
          f'fb {WIDTH}x{HEIGHT}')
