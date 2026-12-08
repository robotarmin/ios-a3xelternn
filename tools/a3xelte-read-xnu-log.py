#!/usr/bin/env python3
"""a3xelte-read-xnu-log.py LAST_KMSG - decode the A2 XNU loader record ("A3XNU002").

LAST_KMSG is TWRP's /proc/last_kmsg (the ESS log_kernel buffer; the loader's page
0x469ff000 is its last 4 KiB). Word layout follows shim/a3xelte/xnu_boot.S,
xnu_boot.c and display_console.c. XNU's own first instruction block writes
"XNUELTE1" to 0x469ff100 (word 32, xnu/patches A5XELTE start.s) before its MMU is on.
Words 40/41: the a3ram console window and the ESS pointer the loader saw; the
console text there (xnu/a3xelte/0301) is printed after the record.
RAM may keep a few bit errors over a warm reset; the record has no checksum.
"""
import struct
import sys

SIG = b"A3XNU002"
XNU_MARK = b"XNUELTE1"
WORDS = 80
LOG_PA = 0x469ff000
KLOG_SIZE = 0x200000
STATUS = {2**64 - 1: "no initrd in the FDT /chosen", 2**64 - 2: "payload header rejected",
          2**64 - 3: "payload RAM window rejected", 1: "loader started",
          4: "segments copied", 5: "boot_args ready, jumping to XNU"}
SEG_STEP = {1: "copying", 2: "zeroing", 3: "cache clean", 4: "segment done"}
DISP_RESULT = {1: "console drawn", 2**64 - 1: "display power domain off",
               2**64 - 2: "DSIM state not 720x1280 command mode, console skipped",
               2**64 - 3: "DECON idle timeout", 2**64 - 4: "DECON stop timeout",
               2**64 - 5: "DECON reset timeout", 2**64 - 6: "DSIM handoff failed",
               2**64 - 7: "DCS column failed", 2**64 - 8: "DCS page failed",
               2**64 - 9: "DCS address-mode read failed", 2**64 - 10: "DCS address-mode write failed"}
DISP_NAMES = ("state power dsim_status dsim_config dsim_size decon fb_start sysmmu clk_gate "
              "dsim_status_after decon_after fb_start_after sysmmu_after").split()


def ring_text(data, rec_off, ring_pa):
    """XNU patch 0301 console copy. last_kmsg is the 2 MiB buffer rotated; the
    record's file offset is the physical page LOG_PA, which fixes the rotation."""
    if not ring_pa:
        print("XNU console copy     loader did not set a3ram (ESS pointer outside log_kernel)")
        return
    if len(data) != KLOG_SIZE:
        print(f"XNU console copy     file is {len(data)} bytes, not the 2 MiB buffer; not decoded")
        return
    off = (rec_off + ring_pa - LOG_PA) % KLOG_SIZE
    two = data + data
    hdr = two[off:off + 64]
    if hdr[:8] != b"A3XLOG01":
        print(f"XNU console copy     no A3XLOG01 header at {ring_pa:#x} (XNU did not reach fbcon_probe,"
              f" or the ring was overwritten): {hdr[:8].hex()}")
        return
    size, _, total = struct.unpack_from("<IIQ", hdr, 8)
    ring = two[off + 64:off + 64 + size]
    raw = ring[:total] if total <= size else ring[total % size:] + ring[:total % size]
    print(f"XNU console copy     {total} bytes written{' (oldest overwritten)' if total > size else ''}:")
    print("-" * 72)
    print(raw.decode("utf-8", "replace").replace("\r", ""))
    print("-" * 72)


def main(path):
    data = open(path, "rb").read()
    offs = []
    p = data.find(SIG)
    while p != -1:
        offs.append(p)
        p = data.find(SIG, p + 1)
    if not offs:
        sys.exit(f"{path}: no {SIG.decode()} record found")
    for o in offs:
        chunk = data[o:o + 8 * WORDS]
        if len(chunk) < 8 * WORDS:
            print(f"offset {o:#x}: truncated record")
            continue
        w = struct.unpack(f"<{WORDS}Q", chunk)
        print(f"record at file offset {o:#x}")
        print(f"CurrentEL / SCTLR    EL{w[1] >> 2} / {w[2]:#x}")
        print(f"x0 (FDT) / Image     {w[3]:#x} / {w[4]:#x}")
        print(f"status               {w[10]:#x}  {STATUS.get(w[10], '?')}")
        print(f"initrd               {w[11]:#x}..{w[12]:#x}")
        print(f"phys_base / mem_size {w[13]:#x} / {w[14]:#x}")
        print(f"entry PA / segs      {w[15]:#x} / {w[16]}")
        print(f"boot_args PA         {w[17]:#x}")
        print(f"last segment         {w[18]} ({SEG_STEP.get(w[19], w[19])})")
        print(f"WTCON at entry       {w[21]:#x}")
        print(f"WDT after arming     WTCON {w[22]:#x} WTDAT {w[23]:#x} WTCNT {w[24]:#x}")
        print(f"display result       {w[77]:#x}  {DISP_RESULT.get(w[77], '?')}")
        print(f"DSIM step / addrmode {w[79]} / {w[78]:#x}")
        print("display regs         " + " ".join(f"{n}={v:#x}" for n, v in zip(DISP_NAMES, w[64:77])))
        print(f"a3ram window / ESS   {w[40]:#x} / {w[41]:#x}")
        ring_text(data, o, w[40])
        mark = chunk[0x100:0x108]
        if mark == XNU_MARK:
            print("XNU marker           XNUELTE1 present: XNU's first instructions ran")
        else:
            close = sum(a != b for a, b in zip(mark, XNU_MARK))
            print(f"XNU marker           absent ({mark.hex()}"
                  f"{f', {close} byte(s) differ from XNUELTE1' if close <= 2 else ''})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
