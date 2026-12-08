# A1: entry probe on the SM-A310F

Goal: first own code on the phone. Learn the exception level, the watchdog state S-Boot leaves,
whether the 4 KiB MMU comes up, and prove that the watchdog recovers a hang. Only BOOT p10 is written.

## What runs

`shim/a3xelte/probe4k.S` + `a3_probe.c` (+ `shim/a5xelte/mmu4k.c` unchanged). In order:

0. If RST_STAT shows our watchdog reset (bit 23, S-Boot `WDT2_RST`), go straight to TWRP (INFORM3 +
   SWRESET) without touching the log page. Added after the first `hold` run looped: a watchdog reset clears INFORM3.
1. If the current EL runs with its MMU on, it stops (`wfe`) and touches nothing. Recovery R1.
2. Zero the log page `0x469FF000` and write the `A3XNU001` signature, then record progress (`stage`).
3. INFORM2 = `0x12345678`, INFORM3 = `0x12345674`: the next reset should start TWRP.
4. Watchdog `0x101C0000` armed: prescaler 256, divider 128, count `0xFFFF`, reset on; PMU reset
   path unmasked as Linux does. Estimated timeout ~32 s if the clock is 66 MHz.
5. Registers: MIDR, MPIDR, MMFR0, PFR0, CNTFRQ, VBAR, RST_STAT, entry watchdog state, ESS pointer.
6. ~0.1 s of arch counter against the watchdog counter (gives the real watchdog rate).
7. EL1 only: build 4 KiB identity tables and enable the MMU (as the A5 probe).
8. Checksum, copy the record to `+0x800`, flush.
9. `probe`: SWRESET, so the phone restarts into TWRP. `hold`: wait; the watchdog must reset it.

Fact sources are listed at the top of `a3_probe.c` and in `docs/a3xelte-hardware.md` §6–7.

## Build and check (PC only)

```sh
sh shim/a3xelte/build-probe4k.sh
mkdir -p out/a1
python3 tools/a3xelte-pack-probe.py stock/boot-stock.img shim/a3xelte/out/probe/Image out/a1/boot-a1-probe.img
python3 tools/a3xelte-pack-probe.py stock/boot-stock.img shim/a3xelte/out/hold/Image  out/a1/boot-a1-hold.img
python3 tools/a3xelte-unpack-bootimg.py -o out/a1/unpack-probe out/a1/boot-a1-probe.img
```

Build of 2026-12-08: Image 24576 bytes each; BOOT 3,258,384 bytes; header id check OK; ramdisk and
DTBH byte-identical to stock; selected revision-2 FDT staged at `0x40507800..0x40520000`.

## Run 1: `probe`

From download mode (Vol Down + Home + Power, then Vol Up):
```sh
heimdall flash --BOOT out/a1/boot-a1-probe.img
```
Heimdall reboots the phone. Expected: S-Boot, a short black screen, then TWRP by itself.
Or from TWRP: `tools/a3xelte-flash-boot-twrp.sh out/a1/boot-a1-probe.img && adb reboot`.

In TWRP:
```sh
tools/a3xelte-capture-a1.sh a1-probe
```

## Run 2: `hold` (watchdog proof)

Same with `boot-a1-hold.img`. **Start a stopwatch when the screen goes dark after the Samsung logo.**
First run (2026-12-08, without step 0): the watchdog reset worked, but INFORM3 was cleared and the phone
looped until Vol Up + Home + Power. With step 0 (2026-12-08, `hwlogs/a1-hold-redirect-20261208-181241`): hang, watchdog reset, our image redirects,
TWRP after 85 s from `adb reboot`, no keys pressed. Note which one and the
time. Then `tools/a3xelte-capture-a1.sh a1-hold`.

## If something goes wrong

| Symptom | Do |
|---|---|
| Black screen, no reset after 2 min | R1: hold Vol Down + Power ~10 s; when the screen goes off, switch to Vol Up + Home + Power for TWRP |
| Reboot loop | Hold Vol Up + Home + Power during the loop (TWRP), or download mode and flash stock BOOT |
| Anything else | `heimdall flash --BOOT stock/boot-stock.img` (R2) |

BOOT has no working OS anyway (no system installed), so leaving a probe in BOOT is harmless.
