# AGENTS.md: iOS 16.7.16 on the Galaxy A3 2016 (SM-A310F, `a3xelte`)

This is the only document for agents. `README.md` is for people who want to install the port; keep
it short and user-facing. Everything else (plans, per-boot reviews, donor notes) was deleted; it is
in git history (`git log --diff-filter=D --stat -- dev/` finds the commit that removed a file, and
`git show <commit>^:<path>` reads it). Branch `metal` is the Metal GPU line (up to boot 52); it has
Wi-Fi bring-up code but never a working connection, so working Wi-Fi exists only on `main`.
Upstream is `orhunnx/ios-a5xelte`.

Update **Current state** below after every milestone and before you stop: commits, CI run IDs,
image hashes, what was observed. Replace superseded text instead of appending a diary.

## Rules

### The phone
- You run `adb`, `heimdall`, `gh` and the repo's scripts yourself; announce every write first.
  `sudo` cannot prompt in this environment: use `pkexec`.
- Writable: **BOOT p10** (test images), **USERDATA p23** (iOS root) and **SYSTEM p20** (kernel log
  ring), each write announced. Never write RECOVERY p11 (TWRP), EFS p3, CPEFS, PARAM p9, RADIO,
  CDMA-RADIO, m9kefs1-3, PERSISTENT, PERSDATA, BOTA0/1, the eMMC boot areas or the GPT.
  Heimdall: only `heimdall flash --BOOT FILE`; never `--repartition`, `--pit`, `--tflash`.
- There is no Android left: never boot the stock BOOT image.
- Do not hold boots back for the battery: XNU charges the phone (charger driver in the kernel).
- **Never stop between arming the USB capture and rebooting.** Start `tools/a3xelte-usblog.sh`,
  write BOOT p10 (if there is a new image) and run `adb reboot` in the same step, then read the log
  live while the phone boots. Do not wait for the owner to report.
- Test boots of new kernel code add `a3wdt_max=N` so a hang returns the phone to TWRP by itself.
- Do as much as possible on the PC (precompute in the image) unless the phone is faster at it.
- Transfers to/from the phone: block-level diffs, parallel streams, all TWRP cores online
  (`tools/a3xelte-pull-userdata.py`, `tools/a3xelte-push-userdata.py`).

### Evidence
- Keep these claims separate: CI build success, kernel log markers, the owner's screen report, iOS
  runtime behaviour. Say which one you have. Mark guesses as guesses.
- A CI run is only "built" when it is green. Check `gh run view ID` before you write that an image
  is coming (run 49408879421 failed while STATUS said it was building).
- Before a boot, check offline that every needed piece is in the image (diff against inventories)
  and fix all gaps in one batch.

### Git and privacy (the repo is public)
- Never commit: `out/`, `backups/`, `stock/`, boot images or unpacked images, the IPSW or any Apple
  binary, Wi-Fi firmware/NVRAM, `out/wifi-fw/a3wifi.conf` (SSID/PSK), `mac.txt`, `.claude/`.
  Boot payloads embed the Wi-Fi PSK and MAC, so an image in git leaks them.
- Never `git add -A` or `git add .`. Add paths by name and read `git diff --cached --stat` first.
- `hwlogs/` is ignored. A log becomes evidence only after `tools/a3xelte-scrub-ids.py DIR`
  (phone on adb) or `--offline`, then `git add -f`. RAM logs (`last_kmsg`) hold bit-flipped copies
  of the serial; the scrubber handles those, but grep for the serial and MAC before committing.
- Commit completed work on `main` (the only working branch). English in commits, docs and GitHub.

### CI (GitHub Actions)
- Ask before starting any workflow run unless the owner said to start it.
- One `xnu.yml` run per boot, carrying every patch for that boot.
- `macos-15-intel` only; never Apple-silicon runners.
- `xnu.yml` builds incrementally; its cache key hashes `xnu.yml`,
  `tools/a3xelte-apply-xnu-patches.py` and `xnu/patches/*.sh`. Editing those forces a full build
  (~17 min instead of ~7).
- Design performance work against the 16.7 ms frame budget as a whole, not one fix per boot.
- Port donor features (the `metal` branch, upstream A5, herolte, SWEET) wholesale instead of re-deriving them.

## Repo map

| Path | What |
|---|---|
| `xnu/a3xelte-series.txt` | Patch order applied to xnu-8796.141.3 (after blacktop's patches) by `tools/a3xelte-apply-xnu-patches.py` |
| `xnu/patches/` | Inherited SWEET/A5 patches used by the series (0001-0117, 0214) + staging scripts |
| `xnu/a3xelte/` | This phone's patches: `03xx` bring-up, `5xx` Wi-Fi/perf/display |
| `shim/a3xelte/` | Boot loader Image S-Boot starts (`build-xnu-boot.sh`); uses `shim/fdt.c` |
| `tools/a3xelte-build-a2.sh` | Loader + ADT (`mkadt_a3xelte.py`) + payload (`mkpayload.py`) -> `boot-a2-xnu.img` |
| `tools/mkiosroot.sh`, `tools/a3xelte-a4-root.sh` | IPSW -> HFS+ root image; A3 root tweaks, optional SSH |
| `userland/a3xelte-sshd/`, `.github/workflows/sshd.yml` | Dropbear/dash/minutils/Procursus overlay; `axset`/`axprobe` |
| `tools/a3xelte-ios-sshd-inject.sh` | Installs the SSH userland + the `com.a3xelte.sshd` job into an image (removes the retired `com.a3xelte.idle`) |
| `tools/a3xelte-ios-services.sh` + `...-disabled-services.txt` | Disable/enable the 90 unused launchd jobs over SSH |
| `tools/a3xelte-usblog.sh`, `tools/a5xelte-log.py` | Live USB console; SYSTEM-ring decoder |
| `tools/a3xelte-flash-*-twrp.sh`, `tools/a3xelte-{pull,push}-userdata.py` | Writes/reads through TWRP |
| `tools/hfs-journal-replay.py` | Replay the HFS+ journal before any Linux write to USERDATA |
| `tools/a3xelte-twrp-*.py` | Rebuild the TWRP in RECOVERY (settings on /cache, M3 theme) |
| `hwlogs/` | Committed (scrubbed) hardware evidence; new captures stay local |

Local, ignored: `out/` (kernels, images, `out/a4/*.img`, `out/wifi-fw/`, `out/ipsw/` with the dyld
cache), `backups/20261208-210456/` (full partition backup), `stock/boot-stock.img`, `ref/`
(`tools/a3xelte-fetch-refs.sh`: LineageOS kernel/device trees, xnu, A5 forks).

## Hardware and boot facts

- Exynos 7580, 4x Cortex-A53 r0p3 (cluster 0), EL1 entry, MMU off, no LSE atomics (CI and
  `a3xelte-build-a2.sh` refuse a kernel with them). PSCI `cpu_on` via SMC. GICv2 at `0x10C01000`
  (GICD) / `0x10C02000` (GICC). Arch timer 26 MHz, CNTFRQ not set by firmware.
- RAM `0x40000000-0x9F6FFFFF` (1527 MiB). Never touch `0x90000000-0xA0000000` (modem, ION, EL3).
  `0x40000000` is the sec_debug magic page: never write. XNU window `0x68000000` + 640 MiB.
- Boot chain: S-Boot loads BOOT at `0x40204800` (kernel runs at `0x40205000`, TEXT_OFFSET
  `0x205000`), ramdisk at `0x42000000`, DTB at `0x48000000`; boot.img v0, page 2048, Samsung DTBH
  `dt.img` (board rev 2), `SEANDROIDENFORCE` trailer; unsigned images boot. Keep the image under
  ~29.9 MiB. Our loader is the "kernel"; the XNU payload (`SWEETXNU`) is the "ramdisk".
- Watchdog `0x101C0000` (~32 s at full count); kernel thread services it (`a3wdt_max=N` stops after
  N s). After a watchdog reset (RST_STAT bit 23) the loader reboots to TWRP (INFORM3 `0x12345674`).
- Panel S6E3AA2 720x1280, MIPI DSI command mode, DECON at `0x14830000`, framebuffer `0x67000000`,
  stride 2880. No hardware backlight control in the port yet (brightness is a software scale).
- eMMC dw_mmc `0x13540000` (IDMAC DMA works, ~50-60 MB/s). Partitions (GPT edited 2026-12-08,
  PIT unchanged): BOOT p10 32 MiB, RECOVERY p11, SYSTEM p20 64 MiB, CACHE p21, HIDDEN p22,
  USERDATA p23 14,496 MiB (15200157696 bytes). Undo: `backups/20261208-210456/gpt-old-34sectors.bin`
  to sectors 0-33.
- Wi-Fi BCM43430 A1 on SDIO dw_mmc1 `0x13550000`; firmware `bcmdhd_sta.bin` + `nvram_net.txt`
  from LineageOS `proprietary_vendor_samsung` a3xelte; MAC from EFS `/efs/wifi/.mac.info`.
  Needs paired 32-bit FIFO access (patch 534 default; the 64-bit path duplicates data).
- Touch IST3032C at I2C `0x50` on gpc3-0/1 (found by scan; the DT's gpc5-2/3 are NFC), power LDO33
  of the S2MPU03 PMIC (I2C `0x66` on HSI2C3). Keys: power gpa2-7, vol+ gpa2-0, vol- gpa2-1, Home gpa2-5.
- GPU Mali-T720 at `0x11400000`, BUCK4; used only for the full-frame copy to the scanout buffer.
- No UART. Feedback: USB live log (`a3usb=1`), the SYSTEM ring (`a5log=1`), `/proc/last_kmsg`
  in TWRP (S-Boot's log, RST_STAT), SSH once iOS is up.
- Keys: TWRP = Vol Up + Home + Power; download = Vol Down + Home + Power, then Vol Up; forced
  restart = Vol Down + Power ~10 s.

## Procedures

**Kernel.** `gh workflow run xnu.yml --ref main` (ask first). Artifact `xnu-kernel` contains
`kernel.development.a5xelte`. A failed build: `gh run view ID --log-failed | grep error:`.

**Boot image** (current daily cmdline, = boot 60/61):
```sh
A4=1 A2_CMDLINE="debug=0xc serial=3 cpus=4 keepsyms=1 -noprogress rd=emmcroot0 emmcroot=USERDATA \
emmcwrite=1 cs_enforcement_disable=1 unentitled_ios_sim_launch=1 ignition_level=1 \
wdt_test=no_user_checkin launchd_unsecure_cache=1 wdt=-1 a5fb_noconsole=1 a3touchpwr=3 a5gpu=8 \
a5fb_perf=1 a3wifi=1 a3apps=1 a3wifi_fifo32=1 a3top=0 a3widgetcap=5 a3fb_cahz=60" \
  tools/a3xelte-build-a2.sh out/ciRUN/kernel.development.a5xelte out/bNN
```
Wi-Fi blobs, `a3wifi.conf` and `mac.txt` are taken from `out/wifi-fw/`. The boot logo is
`out/bootlogo/apple-logo@2x~iphone.png` (copy it from
`/System/Library/PrivateFrameworks/ProgressUI.framework/` on the phone or the root image; Apple's
image, never in git; missing = black boot screen). The loader shows it from 0x67400000 and the
kernel (543) switches DECON to the real framebuffer with iOS's first frame; `a3verbose=1` brings
back the loader/kernel text console (needed to see an early hang or a panic before the first frame). For a diagnostic boot add
`a3usb=1` (USB live log), `a5log=1` (SYSTEM ring), `a3wdt_max=N`, `net_trace=64` (Wi-Fi RX).
`a3fast` defaults to 1 (eMMC DMA, Mali copy, 1.5 GHz CPU, device IRQs, fast Wi-Fi), `a3fast=0`
falls back to the slow paths. `a3idle=N` sets the idle screen-off default (sysctl wins later).

**Flash and boot** (phone in TWRP): `tools/a3xelte-usblog.sh bNN` (if `a3usb=1`) +
`tools/a3xelte-flash-boot-twrp.sh out/bNN/boot-a2-xnu.img && adb reboot`, all in one step.
Read the SYSTEM ring later: `adb shell dd if=/dev/block/mmcblk0p20` then `tools/a5xelte-log.py`.

**Root image.** `pkexec bash tools/mkiosroot.sh OS.dmg SYSTEMOS.dmg APPOS.dmg out/a4/ios-root.img
15200157696`, then `A3_SSHD_STAGE=<sshd artifact> A3_SSHD_PUBKEY=~/.ssh/id_ed25519.pub
[A3_SSHD_HOSTKEYS=dir] pkexec bash tools/a3xelte-a4-root.sh out/a4/ios-root.img`. The image the
phone runs is `out/a4/userdata-boot27.img` (sha256 `53605bf4…`, pre-Metal state, LaunchServices
and PosterBoard reset, SSH + Procursus overlay). Before any Linux write to a USERDATA copy pulled
from the phone, run `tools/hfs-journal-replay.py`, then `fsck.hfsplus -fy`.

**SSH.** `ssh -i ~/.ssh/id_ed25519 root@192.168.0.37` (DHCP on the owner's WPA2 network; key auth
only). Tools: dash, minutils, launchctl, Procursus nano/less/grep/sed/find/top/plutil/uicache/
sysctl/ifconfig/ping/nc/oslog, `scp -O`, sftp; `/usr/bin/sbreload` = `killall -TERM SpringBoard`.
After writing a pref plist with `plutil`, `killall cfprefsd` or it writes its cached copy back.

**After flashing a USERDATA image** (state that lives only on the phone): rerun
`tools/a3xelte-ios-services.sh disable` and reboot; set Reduce Motion/Transparency again with
`axset` (keys `ReduceMotionEnabled`, `EnhancedBackgroundContrastEnabled` in mobile's
`com.apple.Accessibility.plist`; the Settings Accessibility pane crashes).

**Recovery ladder.** Wait 60 s for the watchdog. Forced restart, then TWRP keys. Re-flash a known
good BOOT image from TWRP. TWRP in RECOVERY is `3.2.3-0-a3x2` (settings on /cache, no /data: it
never touches the iOS root); the original image is in `backups/20261208-210456/RECOVERY.img`.

## Current state (2026-12-16)

**Phone:** boot 61 on BOOT p10 (`out/b61/boot-a2-xnu.img` sha256 `6b3cca86…`, kernel run
49403907828, kernel `f3d5bc86…`), USERDATA = `userdata-boot27.img` + live changes over SSH:
Accessibility prefs; the 90-service disable pass **is** active (`launchctl print-disabled system`),
except `com.apple.CommCenter` (re-enabled); `com.apple.CommCenter-noncellular` added to
`/System/Library/xpc/launchd.plist` (old copy: `launchd.plist.pre-commcenter`); `com.a3xelte.idle`
disabled and `kern.a3xelte_idle=0` (2026-12-16).

**Works on hardware** (logs in `hwlogs/` or the live captures kept locally):
- Boot to lock and home screen; touch, all four keys; 32 stock apps installed (clonefile fallback,
  AMFI boot-arg answer); wallpapers/PosterBoard after the data-store reset.
- Rendering: the CPU draws (no Metal on `main`), the Mali GPU copies each full frame to the scanout
  buffer at 400 MHz; CoreAnimation told 60 Hz (`a3fb_cahz=60`). Boot 57: settled home screen 11.7
  swaps/s, ~6 fps shown; UI/compositor (`backboardd`) is the main cost.
- Wi-Fi: WPA2 and open networks, DHCP, Safari (patches 532-537; 537 fixed the pairwise key).
- SSH over Wi-Fi: exec and interactive login; Procursus management tools.
- Screen off/on with the power key. iOS's own Auto-Lock (oslog, 2026-12-16, after CommCenter):
  dim at 20 s, lock + "backlight Off" + RequestPowerChange(0) at 30 s. Root cause of the old
  failure: with no CommCenter, `SBTelephonyManager updateSpringBoard` reset SpringBoard's idle
  timer every second (CTServerConnection error 2/5). The 540 kernel blank is now only a fallback.
- Identity `hw.machine` = `iPhone10,5` (0214). eMMC DMA; 4 cores, CPU raised to 1.5 GHz (boot 15).
  Ported from `metal` without separate hardware evidence here: DVFS governor, thermal throttle,
  charger/fuel gauge (the battery charged over USB in boots 54/56).

**Not working / open:**
1. **Brightness (patch 542, not built yet).** Root cause found in CoreBrightness: it only drives
   a display with an `AppleARMBacklight` service (`backlight-control` = true) and reads
   `IODisplayParameters.brightness {min,max,value}`; the legacy write sets `brightness` and
   `backlight-level` (min..max) with `IORegistryEntrySetCFProperties`. 542 publishes that service
   and dims in hardware through the panel's AID/AOR register (B1h, Samsung `s6e3aa2_a3xe` driver),
   software scale only below AOR 782. `A3_AOR_LINES` (1300) is a guess. 538's swap-record path is
   dead. Check: `sysctl kern.a3xelte_fbstat` (bl_sets, aor, dsi_errors) while moving the slider.
   Next step if AOR dimming looks wrong: full gamma tables (MTP C8h + dynamic AID).
2. **Screen off = panel sleep (patch 542, not built yet).** RequestPowerChange(0) sends DCS
   28h/10h with DECON's trigger stopped; on sends 11h, AOR, 35h, then 29h after 120 ms and reads
   RDDPM (`dpm` in fbstat, 0x9c expected). Vsync drops to 4 Hz while off. Unverified: that the
   panel wakes without a full init (fallback boot-arg `a3panel_sleep=0`), and that the
   TRIGCON/VIDCON1 pause works while DECON runs. 540 now defaults to 0 s and only sets
   `forced_off` when it really turned the panel off; 540 (b) (wake event delivered to iOS) only
   matters if someone turns the kernel timer back on. No CPU suspend: the system never sleeps.
3. Control Center blur: Reduce Transparency set via `axset` (probe reads 1); owner has not
   confirmed the blur is gone. Control Center layout "not fully full screen".
4. USB CDC-ECM is raw frames only (live log), no ifnet; SSH is Wi-Fi only.
5. No cellular, sound, camera, Bluetooth, GPS; no Metal on `main` (the Metal line is branch `metal`).
6. The service pass disables `chronod` (widgets can be added but no longer refresh; re-enable it
   if wanted). `suggestd` (QuickType, ~12 % CPU while typing) is still on: an easy extra disable.
7. **Boot screen (patch 543 + loader, not built yet).** Apple logo from the loader to the lock
   screen, no kernel text. Open: the logo fades to dark mid-boot. boot 57's log has backboardd
   sending RequestPowerChange(0) after its boot-UI frames and (1) later; SpringBoard seems to
   start with the backlight off. Capture a cold boot's SpringBoard/backboardd oslog in boot 62 to
   find who turns it off before fixing it.

**Next boot (boot 62), one CI run:** 541 (fixed) + 542 + 543, cmdline of boot 61 plus `a3usb=1
a3wdt_max=600`. Then over SSH: fbstat before/after the slider, Auto-Lock to panel sleep and wake
(`dpm`), owner's screen report.
