# A4: iOS root on USERDATA, launchd toward SpringBoard

Goal: XNU mounts the iPhone 8 Plus 16.7.16 root from USERDATA p23, launchd runs, SpringBoard is exec'd.
Proof is the console in the SYSTEM log ring (`a5log=1`) and the RAM copy, pulled in TWRP.

Partitions written, owner-approved for A4: BOOT p10, USERDATA p23 (root image, from TWRP), SYSTEM p20
(XNU writes its first 8,193 sectors as the log ring). Nothing else.

## What changes from A3

| | A3 | A4 |
|---|---|---|
| Root | HFS+ RAM disk (`rd=md0`) | `rd=emmcroot0 emmcroot=USERDATA emmcwrite=1` (patch 0108 writes only inside USERDATA) |
| XNU RAM | `0x80000000` + 256 MiB | `0x68000000` + 640 MiB (between S-Boot's framebuffer and the modem area; `tools/mkadt_a3xelte.py`) |
| Watchdog | loader arms it, nobody services it (~32 s) | patch 0302: kernel thread reloads it every 5 s; `a3wdt_max=N` stops after N s, `a3wdt=0` never starts |
| Log | RAM copy only | plus `a5log=1` SYSTEM ring (patch 0110), survives any reset |

Rule 5 (watchdog on every image): with `a3wdt_max=N` the phone resets to TWRP about N+32 s after the
kernel takes over the watchdog, whatever userland does. Without it, only a kernel hang resets it.

## Build (PC)

```sh
I=out/ipsw   # OS, SystemOS and AppOS dmgs from the IPSW (gitignored)
pkexec /usr/bin/bash tools/mkiosroot.sh $I/087-86694-044.dmg $I/087-86588-047.dmg $I/087-86715-047.dmg \
    out/a4/ios-root.img 15200157696           # exact USERDATA size since the 2026-12-08 GPT edit
pkexec /usr/bin/bash tools/a3xelte-a4-root.sh out/a4/ios-root.img
A4=1 A2_CMDLINE="debug=0xc serial=3 cpus=4 keepsyms=1 -noprogress rd=emmcroot0 emmcroot=USERDATA emmcwrite=1 \
cs_enforcement_disable=1 unentitled_ios_sim_launch=1 ignition_level=1 wdt_test=no_user_checkin \
launchd_unsecure_cache=1 wdt=-1 a5log=1 a3wdt_max=300" \
    tools/a3xelte-build-a2.sh out/ci-RUN_ID/kernel.development.a5xelte out/a4
```

## Run (phone in TWRP)

```sh
tools/a3xelte-flash-userdata-twrp.sh out/a4/ios-root.img   # ~15 GB over adb, then full sha256 read-back
tools/a3xelte-flash-boot-twrp.sh out/a4/boot-a2-xnu.img && adb reboot
# wait for TWRP to come back (a3wdt_max + ~32 s), then:
tools/a3xelte-capture-a1.sh a4-root
```

The root image only needs rewriting when it changes. XNU writes to it (journal, `/private/var`), so a
second boot does not start from the same bytes; rewrite it to repeat a first boot.

## Recovery

| Symptom | Do |
|---|---|
| No reset after `a3wdt_max` + 2 min | Vol Down + Power ~10 s, then Vol Up + Home + Power (TWRP) |
| Reboot loop | Vol Up + Home + Power during the loop (TWRP) |
| TWRP shows an error about /data | expected: the rebuilt TWRP has no /data; USERDATA is the iOS root |
| Anything else | download mode, `heimdall flash --BOOT stock/boot-stock.img` (R2) |

USERDATA and SYSTEM hold nothing Android needs now; `docs/a3xelte-recovery.md` R4 undoes the GPT edit.
