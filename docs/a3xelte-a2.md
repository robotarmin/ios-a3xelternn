# A2: XNU entry on the SM-A310F

Goal: XNU's first instructions run on the phone. Proof is the `XNUELTE1` marker in the log page and,
if the panel accepts the console, text and green blocks on the screen. Only BOOT p10 is written.

## What runs

1. S-Boot loads BOOT: kernel = `shim/a3xelte` loader (`out/xnu/Image`), ramdisk = XNU payload.
2. Loader (`xnu_boot.S`): if RST_STAT bit 23 (our watchdog reset) → straight to TWRP, log page untouched.
   EL1 with MMU off required, else `wfe` (same as A1, recovery R1).
3. Log page `0x469FF000` zeroed, `A3XNU002` written. INFORM2/3 set for TWRP, watchdog armed (~32 s, A1-verified).
4. Payload checked, kernel copied to `0x80000000`, ADT + boot_args after it, all inside `0x80000000–0x90000000`.
5. Display console (only if DSIM reports 720×1280 command mode): black screen, white labels
   `XNU ENTRY: / MMU ON: / FP ENABLE: / TUNABLES: / ARM INIT:`.
6. Jump to XNU, MMU off. XNU writes `XNUELTE1` to `0x469FF100`, then draws a green block
   next to `XNU ENTRY:` (x=240), later blocks per checkpoint (patch `xnu/a3xelte/0300`).
7. Console copy (patch `0301`): the loader picks a 256 KiB window in the ESS log_kernel buffer about 1 MiB
   ahead of S-Boot's write pointer (`0x46000200`) and appends `a3ram=<pa>`; XNU's framebuffer console also
   writes every character there. `xnu_record.txt` prints that text after the record.
8. Nothing services the watchdog: ~32 s after step 3 the phone resets, the loader sees bit 23, TWRP starts.

Command line: `debug=0xc serial=3 cpus=1 keepsyms=1` (+ `a3ram=` from the loader). `tools/a3xelte-build-a2.sh` refuses `emmc*`, `a5log` and
`rd=`, so XNU never opens the eMMC in A2 (the driver only starts with `emmcprobe=1` or `rd=emmcroot0`).

## Build (PC only)

```sh
gh run download RUN_ID -R robotarmin/ios-a3xelternn -D out/ci-RUN_ID   # xnu.yml artifact
tools/a3xelte-build-a2.sh out/ci-RUN_ID/kernel.development.a5xelte
```
Output `out/a2/boot-a2-xnu.img` (~16.8 MB; BOOT is 32 MiB).

## Run

Phone in TWRP:
```sh
tools/a3xelte-flash-boot-twrp.sh out/a2/boot-a2-xnu.img && adb reboot
```
Watch the screen and time it from `adb reboot`. Expected: Samsung logo, loader text, maybe green blocks,
then after roughly 40–90 s a reset and TWRP on its own. Then:
```sh
tools/a3xelte-capture-a1.sh a2-xnu
```
`xnu_record.txt` shows the loader status, the display result and whether `XNUELTE1` is present.

## If something goes wrong

| Symptom | Do |
|---|---|
| Black or frozen screen, no reset after 2 min | R1: Vol Down + Power ~10 s, then Vol Up + Home + Power (TWRP) |
| Reboot loop | Vol Up + Home + Power during the loop (TWRP) |
| Anything else | download mode, `heimdall flash --BOOT stock/boot-stock.img` (R2) |
