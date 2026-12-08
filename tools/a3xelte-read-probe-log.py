#!/usr/bin/env python3
"""a3xelte-read-probe-log.py LAST_KMSG - decode the A1 probe record ("A3XNU001").

LAST_KMSG is a copy of TWRP's /proc/last_kmsg (or any dump of the ESS log_kernel
buffer). The probe writes its record twice into the page at 0x469ff000 (second
copy +2 KiB). RAM keeps a few bit errors over a warm reset, so every copy found
is decoded, its checksum checked, and the two copies compared word by word.
Field layout mirrors the enum in shim/a3xelte/a3_probe.c.
"""
import struct
import sys

SIG = b"A3XNU001"
FIELDS = ("sig el sctlr x0 image mpidr mmfr0 pfr0 cntfrq fdt_magic result tcr sctlr_after "
          "midr rst_stat inform3 autodis mask wtcon0 wtdat0 wtcnt0 peris0 wtcon1 wtcnt1 "
          "cntpct1 cntpct2 wtcnt2 vbar x1 x2 x3 ess_ptr variant stage loops checksum").split()
N = len(FIELDS)
CHECKED = FIELDS.index("checksum")
STAGES = {1: "log page ready", 2: "recovery INFORM3 set", 3: "watchdog armed", 4: "registers read",
          5: "counters sampled", 6: "MMU test running", 7: "done, SWRESET requested",
          8: "done, holding for the watchdog"}
RESULTS = {0: "no FDT seen, MMU test not run", 3: "valid FDT, MMU test not run", 4: "4 KiB MMU enabled",
           2**64 - 1: "MMU rejected: no 4 KiB granule", 2**64 - 2: "MMU rejected: MMU already on",
           2**64 - 3: "MMU rejected: Image spans 2 MiB", 2**64 - 4: "MMU rejected: table alignment",
           2**64 - 16: "not EL1, MMU test skipped"}
# Only names S-Boot itself printed for these values (hwlogs/m0-hwinfo-*/last_kmsg.txt:
# "PINRST (0x10000)", "SW_RST (0x20000000)"). The kernel source defines no RST_STAT bits.
RST_BITS = {16: "PINRST", 29: "SW_RST"}


def checksum(words):
    s = 0
    for w in words[:CHECKED]:
        s = ((s << 1) | (s >> 63)) & (2**64 - 1)
        s ^= w
    return s


def decode(words):
    r = dict(zip(FIELDS, words))
    out = []
    el = r["el"]
    out.append(f"CurrentEL           EL{el}" + ("" if el == 1 else "  (A5 saw EL1)"))
    out.append(f"SCTLR at entry      {r['sctlr']:#x}  (MMU {'on' if r['sctlr'] & 1 else 'off'})")
    out.append(f"x0 (FDT) / x1-x3    {r['x0']:#x} / {r['x1']:#x} {r['x2']:#x} {r['x3']:#x}")
    out.append(f"Image address       {r['image']:#x}")
    out.append(f"MIDR / MPIDR        {r['midr']:#x} / {r['mpidr']:#x}")
    out.append(f"ID_AA64MMFR0/PFR0   {r['mmfr0']:#x} / {r['pfr0']:#x}")
    out.append(f"CNTFRQ_EL0          {r['cntfrq']}")
    dc = (r["cntpct2"] - r["cntpct1"]) & (2**64 - 1)
    dw = (r["wtcnt1"] - r["wtcnt2"]) & 0xFFFF
    out.append(f"CNTPCT delta        {dc} in {r['loops']} loop reads")
    if dc and dw:
        hz = dw * 26_000_000 / dc
        out.append(f"watchdog tick rate  {hz:.0f} Hz if the counter is 26 MHz (DTS) -> timeout "
                   f"~{0xFFFF / hz:.1f} s")
    else:
        out.append(f"watchdog tick rate  not measurable (counter delta {dc}, WTCNT delta {dw})")
    out.append(f"FDT magic word      {r['fdt_magic']:#x}")
    out.append(f"result              {r['result']:#x}  {RESULTS.get(r['result'], '?')}")
    out.append(f"TCR / SCTLR after   {r['tcr']:#x} / {r['sctlr_after']:#x}")
    bits = [RST_BITS.get(b, f"bit{b}(unknown; see S-Boot's own RST_STAT line)")
            for b in range(32) if r["rst_stat"] >> b & 1]
    out.append(f"RST_STAT at entry   {r['rst_stat']:#x}  {' '.join(bits)}")
    out.append(f"INFORM3 at entry    {r['inform3']:#x}")
    out.append(f"PMU 0x408 / 0x40c   {r['autodis']:#x} / {r['mask']:#x}  (before arming)")
    out.append(f"WDT at entry        WTCON {r['wtcon0']:#x} WTDAT {r['wtdat0']:#x} WTCNT {r['wtcnt0']:#x}"
               f"  (S-Boot {'left it running' if r['wtcon0'] & 0x20 else 'left it stopped'})")
    out.append(f"WDT after arming    WTCON {r['wtcon1']:#x} WTCNT {r['wtcnt1']:#x} -> {r['wtcnt2']:#x}")
    out.append(f"PERIS gate          {r['peris0']:#x}  (pclk_wdt bit1 {'on' if r['peris0'] & 2 else 'OFF'})")
    out.append(f"VBAR_EL1            {r['vbar']:#x}")
    out.append(f"ESS write pointer   {r['ess_ptr']:#x}")
    out.append(f"variant / stage     {'hold' if r['variant'] else 'probe'} / {r['stage']} "
               f"({STAGES.get(r['stage'], '?')})")
    return out


def main(path):
    data = open(path, "rb").read()
    offs = []
    p = data.find(SIG)
    while p != -1:
        offs.append(p)
        p = data.find(SIG, p + 1)
    if not offs:
        sys.exit(f"{path}: no {SIG.decode()} record found")
    records = []
    for o in offs:
        chunk = data[o:o + 8 * N]
        if len(chunk) < 8 * N:
            print(f"offset {o:#x}: truncated record")
            continue
        words = list(struct.unpack(f"<{N}Q", chunk))
        ok = checksum(words) == words[CHECKED]
        complete = words[FIELDS.index("stage")] in (7, 8)
        print(f"record at file offset {o:#x}: checksum {'OK' if ok else 'BAD'}"
              f"{'' if complete else ' (probe did not finish; checksum is only written at the end)'}")
        records.append((o, words, ok))
    if len(records) >= 2:
        a, b = records[0][1], records[1][1]
        diff = [FIELDS[i] for i in range(N) if a[i] != b[i]]
        print("copies agree" if not diff else "copies differ in: " + ", ".join(diff))
    best = next((r for r in records if r[2]), records[0] if records else None)
    if best:
        print()
        print("\n".join(decode(best[1])))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
