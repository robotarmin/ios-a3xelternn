# STATUS

States: `not started` / `code written` / `works in QEMU` / `works on hardware`.
`works on hardware` requires a log in `hwlogs/` captured by the phone owner. No exceptions.
A passing self-test on synthetic data is **not** hardware evidence.

Current milestone: **M0 (Setup) complete** (2026-12-08). The project is now a fork of ios-a5xelte
(branch `main`, see `dev/a3xelte-port-plan.md`). A1 done on hardware, including hang → watchdog → TWRP. A2: XNU entry marker seen on hardware.
Upstream A5 claims are **not** evidence for this phone; only `hwlogs/` from our SM-A310F counts here.

## Handoff 2026-12-13 late (SSH root + service speed pass)

**Phone state:** booted on the boot 58 kernel/root, Wi-Fi "Telekom-5201e6", DHCP
**192.168.0.37**. `ssh -i ~/.ssh/id_ed25519 root@192.168.0.37` works for exec **and** an
interactive login shell (`# SHELL_OK`, `Darwin iPhone 22.6.0 ... iPad8,6`); allow ~3-4 min
after a reboot for dropbear to bind. This also answers the boot 58 open question: **537 gives
the WPA2 network a lease** and the data path works.

**SSH userland:** dropbear 2024.86 (`ptmx` + the thingino PR #1821 `bidir_fd` fix), dash 0.5.12
(`ac_cv_func_strchrnul=no`; 20H392 libSystem has no `strchrnul`), 11 minutils, launchctl.
CI run **49172007722**; sources `userland/a3xelte-sshd/`, workflow `.github/workflows/sshd.yml`,
installer `tools/a3xelte-ios-sshd-inject.sh`. Host keys are the phone's own and the injector
keeps existing keys (`A3_SSHD_HOSTKEYS` seeds a fresh image); `known_hosts` has
`SHA256:xgbfoJeoI9oivmcGSRzwe2iOmqNw8uKGvrsT7rbAHeY`. Images: `out/a4/ios-root.img` sha256 `35f0f90b…`, `out/a4/userdata-boot27.img` sha256
`53605bf4…` (SSH userland + Procursus management overlay); `out/a4/userdata-sshd-after2-stale.img`
predates the pty fixes, do not push it.
Details: `dev/a3xelte-sshd.md`.

**Service pass:** 90 launchd jobs disabled (`launchctl disable system/<label>`, persisted in
`/private/var/db/com.apple.xpc.launchd/disabled.plist`); after a reboot `launchctl list` went
512 -> 419 and none of the 90 has a PID. Toggle/list: `tools/a3xelte-ios-services.sh
disable|enable` + `tools/a3xelte-ios-disabled-services.txt`; effects and the "never touch"
set: `dev/a3xelte-services.md`. Kept: launchd/SpringBoard/backboardd/runningboardd/logd/
notifyd/configd/wifid/mDNSResponder/lockdownd/keybagd/securityd/installd/containermanagerd/lsd/
cfprefsd/mediaserverd, accessibility/HID/touch, Bluetooth and FairPlay (donor history: removing
those jobs can stall boot).

**Performance reality:** the pass removes background crash loops/heat (Siri TTS, `assetsd`,
Notes widget), not the frame-rate bottleneck. After boot `backboardd` ~35 %, SpringBoard ~7 %,
`wifid` ~4 %; with Safari active, WebKit `WebContent` ~98 %, `backboardd` 76-83 %. UI/compositor
is the remaining cost.

**Caveats / open:**
- `chronod` is disabled, but widgets can still be **added** (SpringBoard hosts WidgetKit
  extensions); what stops is timeline refresh. Re-enable `com.apple.chronod` if widgets should
  update. `suggestd` is still on (QuickType, ~12 % while typing) — an easy extra disable.
- **Reduce Motion is on; Reduce Transparency is set at the API level, visual result not rechecked.**
  The Settings app crashes when opening Accessibility, so both were managed over SSH.
  `ReduceMotionEnabled` in `/private/var/mobile/Library/Preferences/com.apple.Accessibility.plist`
  works. The first attempt used `ReduceTransparencyEnabled`, which iOS does not read: the owner
  still saw Control Center blur and `axprobe` reported `reduceMotion=1 reduceTransparency=0`.
  The real key is **`EnhancedBackgroundContrastEnabled`** (with a “d”); calling libAccessibility's
  setters as user 501 (`_AXSSetReduceMotionEnabled`, `_AXSSetEnhanceBackgroundContrastEnabled`,
  diagnostic `axset` from run 49176660332) made `axprobe` report
  `uid=501 reduceMotion=1 reduceTransparency=1` and cfprefsd persisted
  `EnhancedBackgroundContrastEnabled=1`. **Owner has not confirmed the Control Center blur is
  gone since that setter.** If it is still blurred, next is `killall SpringBoard`/reboot, then
  treat the Control Center blur as a separate port issue. Backup:
  `out/a4/com.apple.Accessibility.plist.bak` (private).
- The Accessibility pref is on USERDATA like the service pass, so flashing an image loses it;
  rerun `axset` (or set `EnhancedBackgroundContrastEnabled=true`) after a flash.
- The service pass lives on the phone's USERDATA, **not** in the two PC images. After flashing
  either image, rerun `tools/a3xelte-ios-services.sh disable` + reboot (SSH itself survives).
- Only the listed tools are shipped (`/bin/head`, `tail`, `ssh` are absent). Wi-Fi `en0` is the
  SSH transport; USB CDC-ECM is still raw frames with no ifnet.


**Handoff (2026-12-09, after boot 13).** **Touch works on hardware.** Boot 13
(`hwlogs/a4-touch-gpc3-20261209-105111/system_log.txt`, run 48269536501 = 0316, BOOT `dc1c0d23…`,
root `53ab4359…` already seeded: lock screen in minutes): on gpc3-0/1 the bit-bang scan finds exactly
one device, 0x50, with SCL = gpc3-1; the controller now moves the pads (`ACK after 203 polls`, 19 SCL
level changes); `IST3032C answers, message 0x8ead8ead, I2C controller`; finger reports with x 22-684,
y 22-1261 (already the 720x1280 panel range); 281 `SWEET HID` touch lines. 29 reports dropped by the
checksum check (`checksum … != …`): open. Owner (not log evidence): touch opens Settings, navigates and
changes settings; very slow but usable. Still in the cmdline: `a3touchdiag=1`, sampler; both can go.
Open: (1) PosterBoard aborts (uncaught ObjC exception on its main queue, 2 CRASH sig 6): wallpaper
"Add New" list empty, lock screen black. (2) Few home-screen apps: the 32 removable apps are in the
image's `/private/var/staged_system_apps`, `containers/Bundle/Application` empty in the image; whether
the first-boot migration installed any is unknown (TWRP has no HFS+; datamigrator exec'd 10 times).
(2a) USERDATA after boot 13 (pulled read only with `tools/a3xelte-pull-userdata.sh`, 17/57 chunks
changed; image private, not in git): `/private/var/containers/Bundle/Application` does not exist; the
32 apps are still in `staged_system_apps`. installd's `mobile_installation.log.0`: first boot at uptime
16:09-16:11 logged `System App Migration is complete` with no install lines; the 16:17 boot scanned
0 bundle containers. `RoleUserMigration.plist` = 00:17:46, `com.apple.migration.plist` LastSystemVersion
20H392, so datamigrator finished. The decision is made by `SystemAppMigrator.migrator`
(DataClassMigrators, logs only to the unified log): it skipped or never requested installs. Its
os_log lines (e.g. `No staged system apps to install`, `Skipping app ... UIDeviceFamily`, `Timed out
after waiting`) are in `/private/var/db/diagnostics`.
Cause found: `sweet-root-tweaks.py` presets `com.apple.migration` LastSystemVersion, so DataMigration
(and SystemAppMigrator) never runs; the staged dir is still full (the migrator empties it at its end).
Owner: the boot must not migrate; install offline instead. `tools/a3xelte-install-staged-apps.sh`
(+ `.py`) writes installd's result for all 32 (bundle containers owned by _installd with MCM
metadata + BundleMetadata.plist, data containers, containermanagerd code-signing rows). The LS
database is kept (no 17-20 min rebuild; owner: phone does minimal work): installd purges its LS
operation journal on the first launch after boot, so instead the PC precomputes one
registerApplicationDictionary: record per app (`/private/var/root/Library/a3xelte/register-apps.plist`)
and the one-shot job `/usr/libexec/a3xelte-register-apps` (userland/a3xelte-register-apps,
ios-helper run 48283886610, ad-hoc 4 KiB pages) registers them at boot, logging to
`register-apps.log` beside it; renames the manifest to `.done` when all are verified. The csstores
deleted by an earlier run were recovered from the HFS+ journal (catalog records -> free blocks).
App extensions are not in the records (LS may or may not scan PlugIns itself). Formats from this phone's own containers and the 20H392 binaries
(SystemAppMigrator, InstalledContentLibrary); not yet seen working on the phone. Not written:
installd's SystemAppInstallState.plist (state numbers unverified).
Boot 14 (BOOT `26c8a05a…`, kernel run 48277940532 = 0317+0318, cmdline as boot 13 minus
`a3touchdiag`, plus `a5gpu=5`; USERDATA image sha256 `0b06e63f…80dc` = boot-13 copy + 32 apps +
register helper): **both written 2026-12-09** (USERDATA all 57 chunks match, BOOT read back). Expect
a green 16x16 square at the screen centre if the Mali job works; apps appear after the helper runs.
**Boot 14 result** (`hwlogs/boot14-20261209-122613`): reached the home screen; owner: touch fine,
no new app icons, no green square seen. Kernel log: Mali job ran (BUCK4 set to 900 mV, readback
0x50; cores powered; `scanout target phys=671bcb80`; `fence=1 ... header=00000001 complete=1`, no
MMU/job fault; scanout pixels are not read back, so the square was probably overwritten by the
first iOS frame - not shown on hardware). Touch 0317: `checksum retries 128, drops 0`, 37 touch-ups.
Helper: launchd `exec a3xelte-register-apps`; its log (USERDATA pull) shows `REGISTER
com.apple.Bridge attempt=1 accepted=1 valid=1` (csstore grew 3637248 -> 3670016), then nothing for
the next app (com.apple.DocumentsApp); no CRASH; lsd idle in every sample. Next: helper with
per-step logs and a 60 s per-app timeout (commit after b9c6b46, ios-helper run 48297640039).
(3) GPU: Mali-T720, same as the A5; port the A5 GPU series rather than start over (owner asked).
GPU stage 1 = **code written** (commit f0bd4b9, patch `xnu/a3xelte/0318`, CI run 48277940532): the
A5's 0125-0135 opt-in `A5XELTEGPU` service, `a5gpu=1..7` (2 = read GPU_ID if S-Boot left the G3D domain
and gates on; 3 = BUCK4 900 mV + TOP/3 clock + core power + one WRITE_VALUE job; 4 = private 16x16
fragment clear; 5 = 16x16 green patch straight into the panel buffer at the screen centre (352,632);
6 = two fenced clears; 7 = tiler + texture sampling). A3 checks against our sources: Mali/CMU/PMU
addresses and IRQs (exynos7580.dtsi), BUCK4 `vdd_g3d` with `g3d_en=1` (DTS:674,725), BUCK4 registers
0x20/0x21 and 6.25 mV steps (s2mpu03.h/.c), 900 mV = A3 DVFS voltage for 160/266 MHz
(gpu_exynos7580.c:53-54). The 0129 BUCK4 helper is rewritten on our HSI2C3 PMIC code with a mutex
shared with touch power. ADT keeps the `gpu` node. Plan: boot 14 = 0317 + 0318 with `a5gpu=5`
(owner looks for a green square in the middle of the Apple logo screen); then stage 2 (A5 0136-0146,
GPU full-frame presentation).
2026-12-09 owner: drop the offline app-registration work ("takes longer than the phone would do by
itself"); focus on the GPU and speed. The helper, its workflow and the staged-apps tools were removed (in git
history before the single-branch commit); USERDATA p23 is being restored to the stock root
`out/a4/ios-root.img` (sha256 `53ab4359…`), so the next boot rebuilds LaunchServices itself (~20 min).
Repo: `main` is the only branch (a3xelte fast-forwarded into it and deleted).
Boot 15 written 2026-12-09: USERDATA = stock root (all 57 chunks match), BOOT sha256 `910da9a1…`
(kernel run 48300919633 = 0319 + 0320; cmdline as boot 14 plus `a5gpu=8 a5fb_gpu=1 a5fb_perf=1
a3cpu=1500`, sampler SpringBoard,backboardd). First boot rebuilds LaunchServices (~20 min). Boot 14 swap counts: ~1.7 swaps/s idle, ~10/s while touching
(CPU rendering). Nothing set the CPU clock (S-Boot's rate). Code written, not yet on hardware:
- `0319` CPU clock: log CPU_PLL/mux/div + a timed add loop at touch init; `a3cpu=800..1500` raises
  BUCK2 (cpu-cluster.0, B2CTRL2 0x1d) to the DT no-ASV voltage (1.2875 V at 1.5 GHz), sets
  DIV_CPU_0/1 (apll_freq[]), runs from the bus PLL while CPU_PLL relocks (table_cpu PMS), switches back.
- `0320` GPU stage 2: A5 0124 + 0136-0146 (full-frame Mali copy IOSurface -> DECON, opt-in
  `a5gpu=8 a5fb_gpu=1`, CPU copy fallback) with 720x1280 / 3072 / 2880 geometry. A5 reached
  full-panel Mali presentation at 0146 on its hardware.
- CI run 48300919633 builds both. Boot 15 plan: `a3cpu=1500 a5gpu=8 a5fb_gpu=1 a5fb_perf=1`,
  sampler + backboardd. If the screen freezes (GPU DMA uncertain), drop `a5fb_gpu=1`. iOS Metal (A5 0156+, userland provider) needs the Mac iPhoneOS SDK.
Boot 15 result (`hwlogs/boot15-20261209-135719`): `0319` logs S-Boot CPU clock 806 MHz (CPU_PLL con
0xa00f8041), raised to 1495 MHz (con 0xa00e6040, BUCK2 0x7d -> 0x8e). Full-frame Mali jobs completed without
faults, but the screen froze on console text: the fragment job bounds were 0 (tile 0,0 only). Fix `0321`
(bounds 44x79 tiles), kernel CI run 48307341661.
Boot 15c (`hwlogs/boot15c-20261209-142447`, GPU off, `a3cpu=1500`): owner "noticeably faster". CPU copy
baseline: ~9.5 fps while touching, avg copy ~2.5 ms, avg wait ~18 ms.
Boot 16 written: BOOT sha256 `0a9f2373…` (0321 kernel, cmdline of boot 15). Expect the whole screen to switch to
the iOS picture once backboardd presents; if console text stays, check GPU write memory attributes/panel mapping.
Boot 16 (`hwlogs/boot16-20261209-143408`): **GPU draws the whole screen** (owner: "the gpu draws", smoother
UI; apps load slowly). Full-frame jobs at G3D 133 MHz: avg copy ~5.9 ms, up to ~10 fps (iOS frame rate).
Boot 17 (`hwlogs/boot17-20261209-145715`, kernel run 48314360109 = 0322 + 0323, BOOT `5ee37568…`, `a3gpu400=1`):
BUCK4 1.0 V, G3D div 0x30 (400 MHz), avg copy ~3.0 ms, up to ~11 fps. eMMC left by S-Boot: clkdiv=1,
ctype=0x10000 (8-bit), uhs=0x10000 (DDR), clksel=0x3040002. **PIO reads ~6.0 MB/s** (754 MiB in 130 s,
avg 37-55 KiB per command), writes ~8-15 MB/s. TWRP's Linux reads the same card at ~238 MB/s (dd, HS400).
Storage is the app-launch bottleneck: next is IDMAC DMA (64-bit descriptors, dw_mmc-exynos layout).
`0324` eMMC IDMAC DMA = **code written** (commit 4f9c2f0, kernel CI run 48319870595 ok, kernel `a7cc13e7…`; boot 18 image `out/b18`, BOOT `8902f820…`, not yet written): opt-in `emmcdma=1`;
read self-test (PIO vs DMA byte compare) and write self-test (SYSTEM log ring tail, restored by PIO) before
use; any DMA error falls back to PIO for the rest of the boot. Boot 18 plan: boot 17 cmdline + `emmcdma=1`;
look for `A3XELTE eMMC DMA: read self-test ok (... DMA .. us, PIO .. us)` and `write self-test ok`.
Boot 18 (`hwlogs/boot18-20261209-152536`, BOOT `8902f820…`): DMA **not used**: read self-test 0
(CMD17 lba 1) timed out, rint=0x2c (CMD_DONE|DTO|RXDR), IDSTS 0 (IDMAC never ran; data stayed in the FIFO),
PIO fallback as designed; owner: no faster. S-Boot MPSECURITY=0xdfe2e492 = DESCTYPE 0. The A3 kernel
(use-smu, FMP_DM_CRYPT=y) sets DESCTYPE 3 + FMP_ENC_ON + bypass region before any DMA. Fix `0326`
(commit d3c7cab, CI run 48324171725 with 0325): same SMU setup, S-Boot values restored on self-test failure.
Next: when run 48324171725 passes, boot 19 = boot 18 cmdline + `a3wifi=1` (A4=1 build into `out/b19`), flash BOOT, capture; check `eMMC DMA: read self-test ok` and `A3XELTE WIFI:` lines.
Boot 19 written 2026-12-09 15:47 (kernel run 48324171725 = 0325+0326, 144 patches, kernel `3396f8fc…`; BOOT `2bc0ea56…` read back; cmdline boot 18 + `a3wifi=1`).
Boot 19 (`hwlogs/boot19-20261209-155130`): **Wi-Fi stage 1 works on hardware**: CMD5 R4 0x20ffff00 (2 functions),
RCA 1, CCCR rev 0x43, CIS MANFID 0x02d0/0xa9a6, F1 up, ALP (CHIPCLKCSR 0x68), ChipID 0x1541a9a6 by CMD53 and
CMD52 = BCM43430 rev 1, package 4, 5 cores; PMIC RTC_BUF 0x1b; WLAN_EN low again. MMC1 card clock: S-Boot had
mux1 0x1 div1 0x34; we set oscillator / div 0 (26 MHz, CIU /4, 6.5 MHz bus). **eMMC DMA still idle**: SMU
DESCTYPE 3 took (mpsecurity dffae492) but CMD17 as boot 18 (rint 0x2c, IDSTS 0), PIO fallback; owner: no
faster. `0327` = read-only IDMAC diagnostics (S-Boot's descriptor ring at 0x45200000, DSCADDR/BUFADDR).
`0328` USB live log = **code written** (opt-in `a3usb=1`): DWC2 device (s3c_udc_otg sequence), 7580 PHY CAL, CDC-ECM
1209:0002, console ring as UDP broadcast :5140 from 192.168.7.2 (no ifnet). PC: `tools/a3xelte-usblog.sh NAME`.
Boot 20 plan = one CI run with 0327+0328; cmdline boot 19 minus `a3wifi=1` plus `a3usb=1`; run the PC script after
`adb reboot`. Risks: VBUS session (forced after 3 s if absent), MUIC routing of the USB lines, USB_PLL rate.
Boot 20 (`hwlogs/boot20-20261209-162158`, BOOT `39f18e74…`, run 48330719753 = 0327+0328): iOS booted normally (launchd
tasks, daemons); owner forced a restart (power + vol-, PINRST) after ~90 s. **USB**: USB_PLL left by S-Boot at 50 MHz
(con0 0xa01900d4), PHY init ok (utmi 0x10, PMU 1), DWC2 SNPSID 0x4f54281a, GOTGCTL 0xd0000 (B-session valid, no VBUS
override needed), host bus reset + **high-speed enumeration**, but no SETUP handled (endpoint masks 0 hide DAINT); host
retried 5 times. **eMMC DMA**: S-Boot ring dumped (64-byte stride: des2 size, des4 buf, des6 next); our CMD17: IDMAC
fetched the descriptor and moved 512 bytes (BUFADDR 0x6ba01000 -> 0x6ba01200, des0 written back 0), but IDSTS stays 0
with IDINTEN 0, so the completion test timed out. Fix `0329` (both).
Boot 21 (BOOT `621f4d13…`, run 48335665690 = 0329; live log `hwlogs/live-boot21-20261209-163047.txt`):
**USB live log works** (CDC-ECM enumerated as `enp0s20f0u2u2u2`, SET_INTERFACE seen, console streamed over UDP
from early boot). **eMMC DMA works**: read 459403 KiB in 11126 ms = 42 MB/s (PIO was ~6 MB/s), write 16 MB/s;
iOS reached backboardd and the touch HID open. Fix next build: 0327's "[before command]" snapshot is logged
on every command (~2800 lines in 1 min) - limit it to the first two. CI: added files/conf/files now stay
incremental, KDK dmg cached (commit b6de6fa).
`0330` written (CI started, not yet compiled/flashed): Wi-Fi stage 2 (firmware download, scan, WPA2 join
with host 4-way, DHCP probe; config out/wifi-fw/a3wifi.conf "ssid=/psk=" lines, git-ignored), power off/restart
(PS_HOLD/SWRESET), eMMC diag cap. Boot image: tools/a3xelte-build-a2.sh adds Wi-Fi blobs when a3wifi=1.
Boot 22 plan: boot 21 cmdline + a3wifi=1. Owner: iOS shutdown did not power off (fixed by 0330, untested).
Boot 22 (BOOT `b9bc5016…`, run 48340958566 = 0330; `hwlogs/boot22-20261209-180517`): eMMC 63 MB/s; power
handler installed and used: iOS shutdown -> PS_HOLD low, phone stayed on (cable) -> SWRESET restart (as designed;
unplugged power-off untested). Wi-Fi stage 2: blobs found, EROM cores CC r49 D11 r39 SDIO r21 CM3 r9 SOCRAM r22
(+0x135, 0x240), then SOCRAM coreinfo read timed out and the host stayed in HLE -> `0331` (passive before RAM
sizing as brcmfmac, CMD53 error recovery; USB log restarts from ring start 3 s after alt 1; usblog.sh NM profile).
`0331` compiled (CI run 48357622856 green), not flashed. `0332` **code written** (not compiled yet; owner:
"add wifi fully so i can connect from the os"; "fix the apps that didnt install"):
Wi-Fi stage 3+4 = donor herolte 0314 layers (sweet_net/sweet_sta/sweet_apple80211, SweetWLAN, SweetNetworkStack;
HackiOS, APSL) on our SDIO driver: en0 in bsdinit_task (address = ADT `/chosen mac-address-wifi0`, the phone's own
from EFS `/efs/wifi/.mac.info`, read with a read-only noload mount into ignored `out/wifi-fw/mac.txt`), ADT
`/arm-io/wlan` so launchd starts wifid, service thread (poll 2/10 ms, rx -> en0, tx queue), escan, WPA2-PSK
(CCMP; CCMP/TKIP group; group-key renewal) and open joins, payload network as standing network; 4-bit SDIO with
1-bit fallback; block-mode CMD53 for frames > 512 bytes. Expect `A3XELTE WIFI: en0 made`, `4-bit bus`,
`first scan: 0, N access points`, `station attached, behind en0`, `CONNECTED to ...`, then configd DHCP on en0
and a Wi-Fi icon. Apps: `a3apps=1` (bsd/dev/a3xelte_apps.c) deletes com.apple.migration.plist after launchd's
mount phase, only while `/private/var/staged_system_apps` still has apps, so datamigrator/SystemAppMigrator
installs the 32 apps as after a restore (same idea as untested commit 880028a). Expect one long boot
(migration + 32 installs) and `A3XELTE APPS: ... removed com.apple.migration.plist: 0`.
0332 also adds the port's first device interrupts (owner: "add it now behind the option ... fastest ways
everywhere"): pe_fiq.c `a5xelte_irq_register()` (GIC-400 SPI -> CPU0, level/edge, enable) and dispatch in
sleh_irq for INTIDs >= 32; handlers mask their source and wake a thread. Opt-in, `a3fast=1` = all (a single
`name=0` overrides): `a3wifiirq` SDIO card interrupt INTID 278 (dw_mmc RINTSTS bit 16, CCCR IEN 7; back to
polling if none in 10 s), `a3wificlk` SDIO 13 MHz (CLKSEL divider 1, ChipID check), `emmcirq` DMA >= 32 KiB
sleeps for DTO on INTID 277, `a3touchirq` gpa1-1 wakeup EINT falling edge (CON 0x704, MASK 0x904, PEND 0xa04)
INTID 41, `a3usbirq` DWC2 INTID 270. Expect `A5XELTE GIC: INTID n ... registered, enabled=1` per driver.
Boot 23 plan: boot 22 cmdline + `a3apps=1 a3fast=1` (if it misbehaves: a3fast=0 = boot 22 behaviour + Wi-Fi/apps).
`0332` compiled (CI run 48364488029 green). Boot 23 (BOOT `0bbef6aa…`, run 48364488029 = 0332; live log
`hwlogs/live-boot23-20261209-190033.txt`, in progress): the system boots; owner: Apple logo with a slowly
filling progress bar (past half after ~15 min), i.e. data migration running (log: datamigrator and
migrationpluginwrapper exec'd, installd up); whether the 32 apps get installed: open (capture pending).
eMMC DMA 50-54 MB/s, but emmcirq stormed: 915746 interrupts for 6675 waits (IDMAC NI/RI/TI status shares the
line, INTMASK does not cover it). Touch report line set up as INTID 41. Wi-Fi: stage 2 again could not read the
SOCRAM core or its wrapper (CMD53 accepted, no data; writes R5 0x18), `implausible RAM size`, WLAN_EN low:
no firmware, no en0 link. `0333` **code written** (owner: "use the fastest ways everywhere"; "dont forget about
the faster solutions"): fast paths default on (a3fast defaults to 1; each self-tests and falls back; a3fast=0 =
old paths): emmcdma, a3gpu400, a5fb_gpu, a3cpu=1500, the IRQs; Wi-Fi a3wificlk = EHS + 26 MHz with an 8-phase
sample scan (13 MHz fallback), a3wifiblk = F1 block-mode RAM transfers (2 KiB/CMD53) and one padded F2 rx read,
a3wifidma = IDMAC with PIO-compared self-test and PIO firmware-download fallback; eMMC IRQ storm fix (IDINTEN 0,
INT_ENABLE only around the sleep); SOCRAM check before passive: logs PMU state, tries HT clock, then all PMU
resources. `0333` compiled (CI run 48372325537 green); boot 24 image built, not flashed.
Boot 23 result (`hwlogs/boot23-20261209-200506`, USERDATA pulled read only into private
`out/a4/userdata-boot23.img`): USB live link dropped at 19:34:41 (cause unknown), rendering stopped a few
minutes before the end, then `a3wdt_max=3600` let the watchdog reset the phone (the cap, not a hang, ended the
boot; boot 24+ drop the cap). installd's `mobile_installation.log.1`: SystemAppMigrator ran, all 32 installs
failed - 24 at staging (`clonefile ... Operation not supported`: HFS+ has no clonefile) and 8 at signature
verification (`0xe8008001` after `amfi_interface_query_bootarg_state returned error Policy not found`) - then
`System App Migration is complete`, `staged_system_apps` emptied, no bundle containers. Migration plist has
no LastSystemVersion (datamigrator unfinished when reset). `0334` **code written**: clonefile copy fallback on
ENOTSUP (vfs_syscalls.c) and an "AMFI" MAC policy answering call 96 (boot-arg state) with 0x86 (the
enforcement-disabled mask read by installd, from the 20H392 shared cache). USERDATA prepared on the PC
(owner approved writing p23): HFS+ journal had 17 pending transactions from the reset - replayed with new
`tools/hfs-journal-replay.py` before any Linux write - then `fsck.hfsplus -fy`, the 32 apps copied back
into `staged_system_apps` from `out/a4/ios-root.img`. New `tools/a3xelte-pull-userdata.py`: 4 MiB block
diff, TWRP cores online + performance governor (TWRP ran 1 core at 400 MHz), 4 parallel phone hash streams:
full compare + 828 MiB pull in 2 min (old 256 MiB-chunk script: ~10 min hashing alone).
Boot 24 (0334; `hwlogs/live-boot24-*`): clonefile copy fallback and AMFI call 96 used; all 32 apps installed
(32 bundle containers, installd log 32 successes, done ~6 min in); eMMC fell to PIO after one DMA timeout
(IDINTEN 0, a 0333 regression) and Wi-Fi block test ran before FBR block sizes (card stuck) -> 0335.
Migration marked done on the PC (LastSystemVersion 20H392) and pushed (3 blocks).
Boot 25 (0335, BOOT `deec3cef…`): **owner: home screen, apps installed, smoother, phone very hot, no Camera
app (expected: no camera driver).** eMMC DMA 52 MB/s; Wi-Fi F1 block mode on, 13 MHz (26 MHz fails all
phases); SOCRAM answers before set_passive, backplane hangs after the SOCRAM reset (bankpda write R5 0x18) ->
`0336` (force ALP 0x21 as brcmfmac, per-step probes). Open: heat (likely CPU 1500 MHz + busy loops; check).
Boot 26 (0336, kernel run 48397688179 `1aecbf36…`, BOOT `c950f6ce…` read back, cmdline = boot 25; live log
`hwlogs/live-boot26-20261209-213642.txt`): Wi-Fi as boot 25 up to the EROM (4-bit, 13 MHz, F1 block mode, SDIO DMA
self-test ok). Every backplane access outside ChipCommon core regs and the EROM fails: CMD53 f1 reads of SOCRAM regs
(0xc000), SOCRAM/CM3 wrappers (0xc408/0xc800/0xb408/0xb800) and ChipCommon PMU (0x860c) time out (rint 0x4, no data),
writes answer R5 0x18 (= state CMD + ERROR bit). After forced ALP: chipid ok, csr 0x61, but SOCRAM resetctl 0x1 and
coreinfo/res_state 0xffffffff; after CM3 disable even chipid reads 0xffffffff; then an endless 0x9800 wr/rd retry loop.
Boot 25 (no force ALP) failed the same way, so force ALP is not the cause. Next idea (not tested): the BCM43430 needs
HT/PMU resources (res_state/min_res_mask via 0x18000618/0x61c, as brcmfmac `brcmf_chip_set_passive` + PMU setup)
before agent/wrapper accesses; also cap the 0x9800 retry loop. iOS side of boot 26: not checked yet.
Boot 26 re-read: the SOCRAM wrapper did answer (IOCTL 0, RESET_CTL 1 = SOCRAM held in reset); the timeouts are
0336's own probe reads of SOCRAM coreinfo/PMU while SOCRAM is in reset, which then hung the backplane (CM3 wrapper
0xb800). Boot 25 hung at bankpda right after our SOCRAM reset, so SOCRAM probably never left reset; no passive-step
CMD53 write was ever read back (the 0x9800 loop is the bounded 50x D11 reset loop). `0337` **code written**:
wrapper-only probes, read-back log after each disable/reset, wait for SOCRAM up, HT request + second reset, bank
writes only when SOCRAM is up. Not compiled yet.
PosterBoard (boot 26: 30 crashes, SIGTRAP, "Too many corpses"): symbolized with the 20H392 shared cache (slide
0x29120000): trap in PosterBoard.framework +0x42998 after `Invalid condition not satisfying: selectedLockPath`
(NSAssert-style) - no selected lock-screen poster in its data store. No quick fix found yet; options: seed a
poster configuration on USERDATA, or patch out the assertion path.
Boot 27 (0337, kernel run 48416791340 `526d3bd0…`, BOOT `6e6381da…`, cmdline = boot 25; live log
`hwlogs/live-boot27-20261209-231901.txt`): CM3, D11 and SOCRAM wrappers all RESET_CTL 1 as found. IOCTL writes
land (0 -> 1 after disable, D11 0x5 after reset) but the FGC bit never reads back and RESET_CTL = 0 never takes
(SOCRAM stays in reset); HT request -> CHIPCLKCSR 0x70 (no HT_AVAIL); the second SOCRAM reset then hung the
backplane. Hypothesis: chip PMU gives the cores no clock (ROM never ran), or write bits are lost. Linux never
touches PMIC RTC_BUF except bit 4, so the 32 kHz-clock idea is unsupported. `0338` (commit 2b70c8a, not compiled):
SDIO-core write/read-back test, wrapper resetstatus, CC/PMU register dump, min_res_mask = max_res_mask.
Earlier note: USB live log = port SWEET 0073-0077 (kernel CDC-ECM + UDP console stream to 192.168.7.1:5140) from DWC3 to the A3's DWC2 (`samsung,exynos_udc` usb@13580000). Later: dropbear SSH over it or Wi-Fi.
Wi-Fi (owner asked 2026-12-09; option a = LineageOS vendor firmware). Chip: **BCM43430 A1** on SDIO
(dwmmc1 0x13550000, SPI 246; WLAN_EN gpd1-0, HOST_WAKE gpa2-3 OOB, `muxenab=0x10`). Firmware from
TheMuppets/proprietary_vendor_samsung lineage-18.1 `a3xelte/proprietary/vendor/etc/wifi/`, git blob
hashes match: `bcmdhd_sta.bin` (sha256 `905563f5…`, "43430a1-roml/sdio … 7.119.13 (A1 Station/P2P)",
no internal supplicant) and `nvram_net.txt` (`11407e58…`, devid 0x43e2, xtal 37.4 MHz) in
`out/wifi-fw/` (not in git). Donor: Xsoleils herolte 0308-0315 (BCM4359 PCIe msgbuf; reusable: host
WPA2 supplicant 0313, en0 + Apple80211 + IONetworkStack 0314, ADT `/arm-io/wlan` so wifid starts).
New for us: SDIO host + Broadcom SDPCM/BCDC bus. Stages: 1 SDIO bring-up + ChipID; 2 firmware/NVRAM
download, F2 frames, BCDC ioctls, scan; 3 WPA2 join + DHCP; 4 en0/Apple80211/wifid.
Stage 1 = `0325` **code written** (commit 02270ef, CI run 48323270708, opt-in `a3wifi=1`): MMC1 clock
from the 26 MHz oscillator, pins, WLAN_EN, SDIO CMD5/3/7, CCCR/CIS, F1, ALP, ChipID. Expect
`A3XELTE WIFI: chip 0xa9a6 … rev 1`.
TWRP a3x2 (Material 3 theme, `tools/a3xelte-twrp-m3.py`) written to RECOVERY (owner-approved 2026-12-09),
readback `263151f9…` (About fix; first write `b84e1824…` hid About); boots, theme + includes load, startup restore/reload ran (`/tmp/recovery.log`).

| Area | State | Evidence |
|---|---|---|
| Repo layout, .gitignore (no Apple/Samsung binaries) | code written | repo tree (not committed yet) |
| Reference sources pinned (`tools/a3xelte-fetch-refs.sh`) | code written | commits listed in `dev/a3xelte-hardware.md` |
| `dev/a3xelte-hardware.md` from DTS/kernel source | code written | citations in file; board revision, EL, load address, UART voltage, WDT clock still UNKNOWN |
| Backup procedure (`dev/a3xelte-recovery.md`, `tools/a3xelte-backup-partitions.sh`) | code written; **full backup waived by owner** (2026-12-08: "no system installed") | only BOOT was read (`hwlogs/m0-boot-stock.sha256`) |
| EFS separate backup | **waived by owner** (2026-12-08) | none. EFS (IMEI/radio calibration) is unrecoverable if ever damaged. We still never write it. |
| Hardware info capture (`tools/a3xelte-collect-hwinfo.sh`, `tools/a3xelte-scrub-ids.py`) | works on hardware | `hwlogs/m0-hwinfo-20261208-172904/` (TWRP 3.2.3-0, BL A310FXXS5CTJ2) |
| S-Boot load addresses (kernel 0x40205000, ramdisk 0x42000000, DTB 0x48000000) | works on hardware (observed, not yet used by our code) | `hwlogs/m0-hwinfo-20261208-172904/sboot_log_excerpt.txt:221-300` |
| No-UART feedback: S-Boot log + RST_STAT readable via `/proc/last_kmsg` in TWRP | works on hardware (observed) | `hwlogs/m0-hwinfo-20261208-172904/last_kmsg.txt` |
| PIT dump / BOOT partition name | works on hardware | `hwlogs/m0-pit.txt`: `BOOT`, flash file `boot.img`, 65536 blocks (32 MiB). `heimdall flash --BOOT` is the right command. |
| BOOT unpacker (`tools/a3xelte-unpack-bootimg.py`) | works on hardware data | parsed the real BOOT dump (`hwlogs/m0-bootimg-report.md`) and the TWRP 3.7.0 image; synthetic self-test passes |
| Stock BOOT format documented (`dev/a3xelte-bootimg.md`) | works on hardware (format read from the phone's BOOT) | `hwlogs/m0-bootimg-report.md`, `hwlogs/m0-boot-stock.sha256` |
| UART jig wiring / voltage | not planned | owner has no jig (2026-12-08). Feedback goes through the screen, `/proc/last_kmsg` and `/proc/reset_reason` read in TWRP |
| Fork of orhunnx/ios-a5xelte (`a3xelte` branch, base `003f32f`) | code written | `git log`; port plan `dev/a3xelte-port-plan.md` |
| A1 probe on SM-A310F: EL1, 4 KiB MMU, marker, reboot to TWRP | **works on hardware** | `hwlogs/a1-probe-20261208-180437/probe_record.txt` (EL1, MMU result 4, both record copies checksum OK) and its `last_kmsg.txt:22937-23096` (S-Boot: our image started, then SW_RST with INFORM3 recovery, TWRP) |
| Watchdog `0x101C0000` resets a hang | **works on hardware** | `hwlogs/a1-hold-20261208-180836/`: S-Boot `WDT2_RST (0x800000)` four times (`last_kmsg.txt:22721` on); timeout ≈32.3 s from counter cross-check |
| Hang → TWRP automatically (redirect on watchdog reset) | **works on hardware** | `hwlogs/a1-hold-redirect-20261208-181241/last_kmsg.txt:24483-24984`: hold image hangs, `WDT2_RST`, INFORM3 = 0, our image redirects, `SW_RST` + "INFORM3 = 12345674 ... REBOOT_MODE to 4", TWRP after 85 s with no keys. The hung run's record survived (`probe_record.txt`, stage 8, both copies OK). Needed because a watchdog reset clears INFORM3 (`hwlogs/a1-hold-20261208-180836/last_kmsg.txt:22894`) |
| A2 loader + XNU entry marker, a3xelte RAM window + ADT, 720×1280 console (`dev/a3xelte-a2.md`) | works on hardware (XNU entry marker); screen: XNU panics | `hwlogs/a2-xnu-20261208-195006/xnu_record.txt`: loader status 5 (jumped to XNU at PA 0x81415488, RAM 0x80000000+256 MiB), display result 1 (console drawn, DSIM 720×1280), **`XNUELTE1` present** at 0x469FF100. `sboot_lines.txt`: WDT2_RST then SW_RST; TWRP 59 s after `adb reboot`, no keys. BOOT sha256 `5d925dd1…1c82`, kernel run 48128922655 (118 patches, sha256 `3490d486…238b`). Screen (owner report, 2026-12-08): XNU panic text, last line "handshake structure not initialized" (printed by `panic_spin_shmcon` after the panic report, so XNU reached VM init, fbcon and its panic path). Panic reason: not yet captured. |
| A3 4 cores, GICv2, timer, RAM-disk root, eMMC read | works on hardware (4 cores, eMMC read, RAM-disk root; timer not checked directly) | rows "A3: …" below |
| A4 iOS 16.7.16 (iPhone 8 Plus) root on USERDATA p23, log ring on SYSTEM p20, launchd → SpringBoard | works on hardware (eMMC root, launchd, SpringBoard and backboardd up, frames presented); **owner saw the lock screen and home screen** (boot 7, A5 row) | `hwlogs/a4-root-20261208-225250/system_log.txt` (SYSTEM ring, survived the reset): `BSD root: emmcroot0`, `/sbin/launchd` exec, libignition, launchd boot tasks fsck → mount-phase-1/2 → data-protection → keybag → usermanagerd, `Early boot complete. Continuing system boot.`, `exec SpringBoard` twice, no `exec backboardd`, no kernel panic in 600 s. `driverkitd` killed by jetsam (reason ns 1 code 7, per-process limit). 435 `hfs: set hardlink bit` lines (Linux-made hard links) slowed the console; patch 0304. Root image sha256 `ca9a82e5…bb3f` written in 57 verified 256 MiB chunks. BOOT sha256 `1c08699c…fb27` (kernel run 48155294103, RAM 0x80000000 + 256 MiB, `a3wdt_max=600`). Owner saw console scrolling, no picture. **Boot 3** (`hwlogs/a4-root-20261208-233540`, BOOT `0e2433a9…b9d7`: 640 MiB, `display-scale` 2, 0304/0305, no console redirect on SpringBoard/backboardd): `exec SpringBoard`, `exec backboardd`, no CRASH, 8 hard-link notes; backboardd has not opened AppleCLCD in 341 s (owner reset); `logd_helper` used >50% CPU for 180 s, 89.9 s of it system time. | **Boot 4** (`hwlogs/a4-root-20261209-002530/xnu_record.txt`, kernel run 48179058471 with 0306, BOOT `85104dbe…`, clean root `46c089f0…`, `a3wdt_max=1200`): line 1006 `SWEET FB: display on`; backboardd creates IOSurfaces 2/3 720x1280 BGRA and swaps them (`SWEET FB: swap 1…8 … 720x1280`); line 1953 `SWEET FB: display off` (same sequence as the A5's 0117 boot). Owner saw the Apple logo. No CRASH of SpringBoard/backboardd; driverkitd jetsam-killed (sig 9) as before; `a3wdt_max=1200 s reached` → TWRP at 00:25. |
| eMMC multi-block transfers (patch `0306`, CMD18/CMD25 + CMD12) | works on hardware | `hwlogs/a4-root-20261209-002530/xnu_record.txt`: `multi-block up to 256 sectors`, `first multi-block CMD18 ok (lba=1098656, 8 sectors)`, `first multi-block CMD25 ok (lba=507905, 27 sectors)`, no `single-block from now on`. No `caught burning CPU` report in 1200 s (boot 3 without 0306: logd_helper 89.9 s system CPU in 180 s). |
| A5 display bridge 720×1280, keys, IST3032C touch | keys/HID: **works on hardware** (all four physical keys); touch: **works on hardware** on gpc3-0/1 (boot 13, `0316`; gpc5-2/3 were the NFC lines); LDO28/29/33 enable works on hardware; battery: static 100 % works on hardware (`0311`) | `hwlogs/a4-keys-20261209-010124/xnu_record.txt` (kernel run 48184985895 = 0307, BOOT `eb31826b…`, `a5fb_keep_on=1 sweethidtest=120`): `A5XELTE KEYS: GPA2 con=0 dat=0xa3` (all four keys read released, active low), `SWEET HID: buttons registered`, `touch registered`, both opened by backboardd's `IOHIDEventServiceUserClient`; 10 fake Home presses `key 0x40 down/up (1 clients)`, each of the first three followed by `SWEET FB: display on`; two `display-off request ignored (a5fb_keep_on)`; swaps up to at least #24 (only 16 logged); only crash driverkitd (jetsam). Screen content unknown (nobody watching); patch `0309` adds a logged brightness map. Touch boot (`hwlogs/a4-touch-20261209-012451/xnu_record.txt`, run 48187664397 = 0308, BOOT `f51e6ef1…`): before muxing `gpc5 con=0 pud=0x55 dat=0xc` (both bus lines high), `gpa1 dat=0x2a` (INT high), `i2c con=0xa stat=0`; first read `failed 3 stat=0xf0 con=0xe0` (address phase never completed: START sent, no pending), then `failed 2` (bus busy) for all 12 tries. TWRP's Linux on the same phone binds `ist30xx-ts` at `13850000.i2c` 0x50 with pins `i2c7-bus` = gpc5-3/gpc5-2, function 2, pull-up 3 (read from TWRP `/proc/device-tree`), so the address and pins match. | **Boot 7** (`hwlogs/a4-home-20261209-082822/xnu_record.txt`, run 48192406798 = 0309, BOOT `96ace945…`, `a5fb_keep_on=1 sweethidtest=120 a3fbdump=60`): physical keys `A5XELTE KEYS: key=0` (power) 28, `key=1` (vol+) 10, `key=2` (vol−) 11, `key=3` (Home) 4 press/release pairs; `SWEET FB: frame at vsync … N swaps` rising to 563; only crash driverkitd; `exec PosterBoard` once, no crash; 101 `exec bluetoothd`, 111 `exec fairplayd.H2` in ~20 min. **Owner's screen report (not log evidence):** iOS lock screen (status bar "iPhone", empty battery, red clock, console text over it); Home unlocks to a correct-size home screen with dock, widgets and app icons on a black background; power requests screen off (ignored by `a5fb_keep_on`); volume keys show the volume HUD and change the level; no touch. **Boot 8** (`hwlogs/a4-batt-touch-20261209-083410/system_log.txt`, run 48250698504 = 0310+0311, BOOT `5d7a06fa…`, `a5fb_noconsole=1 a3fbdump=60`, no `a5fb_keep_on`; owner forced TWRP): `SWEET BATTERY: static fallback, 100% 4200mV external=1`; touch: `CMU EN_PCLK_PERIC=0x53fbfff` (i2c2 gate bit 9 on), GPIO lines both high, bit-bang `addr-ack=1` (NACK) for both pin assignments with no clock stretching, controller still stalls (`stat=0xf0`). iOS: `display on`, swaps, `display off` (line 965); later power/Home presses reach the HID client (`key 0x30/0x40 down (1 clients)`) but iOS sends **no** display request (boot 7 sent one per press): screen stayed black (owner). **Boot 9** (`hwlogs/a4-ldo33-20261209-090059/system_log.txt`, run 48253918957 = 0312, BOOT `f8df4d95…`, root `6ec06103…` without bluetoothd/fairplayd jobs, `a5fb_keep_on=1 a3touchpwr=2 a3touchlog=40 a5fb_noconsole=1 a3fbdump=60`): lines 724-727 `S2MPU03 ID=0x2 L33CTRL=0x3c (enable bits 0, vsel 0x3c)`, `writing L33CTRL 0x3c -> 0xfc`, `LDO33 on at 3.3 V, readback 0xfc`; then bit-bang `addr-ack=1` (NACK) on both pin orders, controller `probe read 0…11 failed` (`stat=0xf0`), `IST3032C at 0x50 not answering; touch off`. iOS: one `exec SpringBoard`, 6 swaps total over 9 one-minute dumps (vsync 3540…31860), last dump is the Apple logo; **no `exec PosterBoard`** (boots 4, 7 and 8 have it; boot 7 at about minute 3), no AccessibilityUIServer/InCallService; only crash driverkitd (jetsam). Owner: stuck on the Apple logo; forced restart (S-Boot `PINRST (0x10000)`). Cause not known: root change or `0312`. **Boot 10** (`hwlogs/a4-nopmic-20261209-091430/system_log.txt`, same kernel and root as boot 9, `a3touchpwr=0`, BOOT `08a13aa2…`): no PMIC lines, one `exec SpringBoard`, no `exec PosterBoard` in 6 one-minute dumps (4 swaps), only crash driverkitd; owner forced TWRP (`PINRST`). So the boot 9 stall is not `0312`. (`exec PosterBoard` is used only as a sign that SpringBoard reached lock-screen setup; PosterBoard itself is not known to work.)
| XNU CI build (GitHub Actions on owner's fork) | works on hardware (entry marker only) | Run 48128922655 (macos-15-intel): "all 118 patches applied" (0001–0117 + `xnu/a3xelte/0300`), `kernel.development.a5xelte` 16,513,256 bytes, sha256 `3490d486…238b`; binary contains the 720×1280 block addresses and stride 2880, none of the A5 ones. Ran to the `XNUELTE1` marker on hardware (A2 row). Earlier run 48121643713: 117 patches, A5 screen layout. |
| XNU console copy in RAM (`a3ram=`, patch `0301`) | works on hardware | `hwlogs/a2-xnu-ram-20261208-202217/xnu_record.txt`: 3087 bytes of XNU console text read back from TWRP `last_kmsg` (ring at 0x468c2000, ESS pointer 0x469c2c18). Kernel run 48136043742. |
| A2 XNU progress | works on hardware (kernel boots to the root-device wait) | `hwlogs/a2-xnu-compat-20261208-204622/xnu_record.txt`: kernel run 48141541416 (A53 firehose, 0 LSE), cmdline + `-noprogress`, ADT compatible lists A5 names. Console: platform expert registered, `cpu=0 came alive; SGI1 OK`, A5XELTE AMFI/Sandbox, HFS registered, mbinit, network interfaces, then `Waiting on ... IOMedia ... Apple_HFS` (no root given). No panic; watchdog reset to TWRP in 60 s. Earlier stops, each fixed: LSE in libfirehose (`hwlogs/a2-xnu-ram-*`), `pe_init.c:314` progress assert (`hwlogs/a2-xnu-a53fh-*`), no platform driver for `samsung,a3xelte` (`hwlogs/a2-xnu-noprogress-*`). |
| A3: 4 CPUs (PSCI CPU_ON, GICv2 SGI1) | works on hardware | `hwlogs/a3-cpus4-20261208-204808/xnu_record.txt`: `cpus=4`: cpu1-3 `PSCI CPU_ON rc=0`, `came alive; SGI1 OK`, `4/4 CPUs initialized, SGI1 verified`, `mcache: 4 CPU(s)`; then the root-device wait, no panic. Now the default cmdline. |
| A3: eMMC read (XNU `a5xelte_emmc`, read-only) | works on hardware | `hwlogs/a3-emmc-20261208-204945/xnu_record.txt`: `emmcprobe=1`: `host ctrl=10 status=8906`, `GPT SYSTEM first=507904 sectors=6144000 read-only`; TWRP sysfs agrees (p20 start 507904, size 6144000). No write path enabled (no `emmcwrite`/`a5log`). |
| A3: RAM-disk root mount (`rd=md0`, empty 8 MiB HFS+) | works on hardware | `hwlogs/a3-ramdisk-20261208-205509/xnu_record.txt`: `Added memory device md0`, `BSD root: md0`, `hfs: mounted A3XNU on device b(1, 0)`, then `/sbin/launchd` exec fails errno 2 (empty volume, expected). BOOT 25,210,896 bytes. |
| eMMC GPT resize (owner decision; PIT unchanged) | works on hardware | TWRP sysfs after reboot: SYSTEM 64 MiB @507904, CACHE 200 MiB @638976, HIDDEN 16 MiB @1048576, USERDATA 14,496 MiB @1081344; GPT sectors 0–33 sha256 `f728b994…a9d0` kept by S-Boot; CACHE reformatted ext4 and mounts. Full backup first: `backups/20261208-210456` (25 images, hashes verified; not in git). Normal boot path also fine: XNU `GPT USERDATA first=1081344 sectors=29687808 read-only` (`hwlogs/a3-emmc-resized-20261208-212302`). |
| TWRP keeps settings on CACHE, no `/data` (RECOVERY rebuilt, owner-approved) | works on hardware | Booted from RECOVERY (`bootmode=2`): `Settings storage is '/cache'`, `InfoManager loading from '/cache/TWRP/.twrps'`. RECOVERY readback sha256 `a54b3d4c…40d5`. `tools/a3xelte-twrp-settings-on-cache.py` reproduces it byte-for-byte. |
| XNU RAM window 0x68000000 + 640 MiB (now default; A2/A3 used 0x80000000 + 256 MiB) | works on hardware | `hwlogs/a4-root-20261208-233540/system_log.txt`: `vm_page_bootstrap: 151842 free pages` (was 55167), boot through launchd and backboardd. Needs patch `0305`: without it the A5 early framebuffer mapping replaced the VA=PA table of the kernel (`hwlogs/a4-root-20261208-224033`: `XNUELTE1`, then `WDT2_RST`). Kernel run 48171648037 (123 patches). |
| Kernel watchdog service thread (patch `0302`, `a3wdt_max=`) | works on hardware | `hwlogs/a4-root-20261208-225250/system_log.txt`: `A3XELTE WDT: a3wdt_max=600 s reached, letting the watchdog reset the phone`; TWRP back 683 s after `adb reboot` (S-Boot `WDT2_RST`, then our redirect). |

## Handoff 2026-12-12 (main reset to boot 27/27b + the dev Wi-Fi and non-Metal performance port)

Owner decision: `main` is the pre-Metal tree again (reset to `79a9d9a`, boot 27/27b: the CPU
draws, the GPU only copies the full frame; apps and wallpapers work) and now carries the
current Wi-Fi stack plus every non-Metal speedup from `dev`. `dev` is left unchanged and stays
the Metal line.

- 32 patches `500`-`531` appended to `xnu/a3xelte-series.txt` after `0338`. All 188 entries
  apply to vanilla xnu-8796.141.3 with blacktop's patches (checked locally with the CI
  applier; the staged HFS/libpthread/BearSSL sources were fetched as build.sh does).
- Wi-Fi (from dev `0414`-`0475`): CMD52 register writes, RAM write method probe, CMD53 drive
  phase, Linux bus/DMA/IDMAC programming, block-mode padding, 4-way link, SDIO IRQ ack and GIC
  mask, DHCP evidence, Apple80211 scan length and scan request.
- Non-Metal performance (from dev `0418`-`0472`): charger/fuel gauge, CPU thermal throttle +
  frequency governor + per-step BUCK2 DVFS + 1500 MHz when the rail covers it, PMIC bus mapped
  once, CoreAnimation timer coalescing off + 120 Hz, widget CPU cap/top sampler, AKS log rate
  limit. eMMC DMA and the device interrupts are already in the boot 27 baseline (`0324`-`0333`).
- Mixed dev patches were split per file; each `5xx` patch header lists what was skipped (Metal
  payloads, `A5XELTEGPUAS1`/`NativeQueue`, launchd/compiler jobs). Metal `0339`-`0413` and the
  later Metal-only work are not in `main`.
- Kernel build on `main`: the first run (49032353961, commit `57d1252`) was canceled in Deps:
  the boot 27 workflow still ran Homebrew, which has no Intel bottles. `main` now carries dev's
  no-brew CI (`tools/ci-tools.sh`, series check, extras only on failure); new run 49033802335
  (macos-15-intel, DEVELOPMENT, A5XELTE, commit `5faa4b9`).
- USERDATA p23 was written from TWRP with `out/a4/userdata-boot27.img` (owner-approved):
  486 differing blocks / 1944 MiB, all read back and verified; the phone now matches the
  pre-Metal image.
- Next: when the kernel is green, build the boot image with the boot 27 cmdline and flash BOOT
  p10. The phone USERDATA must go back to the pre-Metal state first: `out/a4/userdata-boot27.img`
  (15.2 GiB, sha256 `a89c610e02108196…`). Confirm it carries the boot 27b poster fix before
  writing; the USERDATA now on the phone is the Metal-era one (boot 51/52, compiled shader cache).

## Boot 53 (2026-12-12): first pre-Metal boot with the ported stack
- Kernel run 49033802335 green in 17m12s (commit `5faa4b9`, no-brew CI); kernel sha256
  `c4dc0daf724fde45d0a781f5b1da42eaf0616f5c7ac5b042bdc3a92699f144a8`.
- Boot image `out/b53/boot-a2-xnu.img` sha256 `f0007167fdcd48497e81ab9ea57539449095aa1b9dba24f20351208229f57cc2`,
  built with the boot 27/27b cmdline (`out/b24-cmdline.txt`; Wi-Fi firmware/NVRAM/MAC embedded).
  BOOT p10 flashed from TWRP and read back: hash matches.
- Rebooted; the phone left TWRP and the kernel's CDC-ECM interface enumerated
  (`enp0s20f0u2u2u1`), so the new kernel is alive. Live capture:
  `hwlogs/live-boot53-20261212-234024.txt`.
- USERDATA is the verified boot 27b image; its LaunchServices csstores are renamed
  `.bak-boot27`, so this first boot rebuilds LaunchServices (~17-20 min) before the
  home screen. PosterBoard's data store is renamed too (boot 27b poster fix).

## Handoff 2026-12-13 (Wi-Fi 532, screen turns off again)

**Logs pulled from the phone** (TWRP, read only): `/proc/last_kmsg` (an S-Boot record of the
recovery boot; no XNU record) and the SYSTEM p20 ring. Ring flush #55, 801,688 of 4 MiB, one
boot, no wrap: a boot on the boot 27b USERDATA that reached the home screen (last line
`A5XELTE FB: swaps=60 swap_hz=11.7 shown=31 fps=6.0`). Decoded copy, private and untracked:
`hwlogs/ring55-20261213/system_log.txt` (sha256 `9f1ebb69…`), raw ring and `last_kmsg.bin`
beside it.

**Wi-Fi on main is dead in that boot, and the log says why.** The radio never gets firmware:

    A3XELTE WIFI: CMD53 rd f1 0x8000 timeout rint=0x24 got 512/512     <- all 512 bytes read
    A3XELTE WIFI: RAM read at 0x18108000 failed (60)
    A3XELTE WIFI: F1 block mode self-test failed; 64-byte pieces (bus fine)
    A3XELTE WIFI: DMA read self-test failed (8 ok, 0 failed); PIO
    A3XELTE WIFI: 0419 RAM write CMD53 4-byte: (0/0) read 11223344 11223344 LOST
    A3XELTE WIFI: 0422 drive phase 0..7 + 1-bit bus: ... LOST
    A3XELTE WIFI: firmware written in 288 ms (1270 KB/s, 0 DMA transfers); verifying
    A3XELTE WIFI: firmware verify failed at 0: read 00000000 00000000 want 00000000 f91e0000
    A3XELTE WIFI: stage 1 done; WLAN_EN low

So the 50 MHz F1 block-mode read completes (`got 512/512`) but its DTO status bit never comes.
The old code failed that read, which failed the block-mode probe and then the DMA probe, and the
firmware went out over the 50 MHz PIO path, which lands only the first 4-byte word of a CMD53
write. This is not specific to the pre-Metal tree: the same sequence is in 2 of the 8 boot 51
captures (`hwlogs/live-boot51-…`: lines 27559/29131), while the other 6 joined in 726-754 ms.
`a3xelte_wifi.c` is byte-identical on both branches (checked by re-applying each series' patches
for that file in order and diffing), so the bug is in dev too.

**Fix 532** (`xnu/a3xelte/532-a3xelte-wifi-block-read-dma-probe-retry.patch`, last in the series):
- `w_cmd53_rdb`: a deadline expiry with all `n` bytes already drained is the end of the transfer;
  clear RXDR/DTO, reset the FIFO, accept it (logged once). Callers validate the data (EROM compare,
  firmware readback), so an incomplete transfer is still caught.
- `w_bus_fast`: the F1 block-mode probe is retried up to 3 times with an F1 abort/host recovery
  between attempts before falling back to 64-byte pieces.
- `w_dma_setup`: the same 3 attempts for the DMA probe, so one lost transfer no longer disables
  DMA, the only firmware write path that works at 50 MHz.

**Screen turn-off is back.** The RequestPowerChange(0) path (fade to black, vsync idle) is in
main and identical to dev; only the boot 27 cmdline kept `a5fb_keep_on=1`, and the ring has the
proof that it is the only blocker: `A5XELTE FB: display-off request ignored (a5fb_keep_on)`
twice, then a power-key press (`key=0`) and `SWEET FB: display on`. Boot 54's cmdline
(`out/b54-cmdline.txt`) is boot 27's without `a5fb_keep_on=1` (and with `net_trace=64` for
Wi-Fi RX evidence); README's install cmdline drops the flag too. Panel power itself stays as it
was (AMOLED black, panel powered), the same behaviour as dev.

**Not yet done:** build (xnu.yml on `main` with 532), boot image, flash, and a captured boot
that must show `F1 block mode on`, `DMA read self-test ok`, `firmware readback ok`, a 4-way and
`CONNECTED`; then whether DHCP gets an address (`net: en0 IPv4` / `net: DHCP` / `net_trace`).


### Boot 54 result (2026-12-13, main + 532, cmdline without a5fb_keep_on)
Kernel run 49141227426 green in 7m07s, kernel sha256 `ce3ca0d3…`; image
`out/b54/boot-a2-xnu.img` sha256 `4397669166de911081e4fb6d7c1b45842a9d0e335cc01fbfeb1e5f0566c65ec8`,
BOOT p10 written and read back. Live capture `hwlogs/live-boot54-20261213-184419.txt` (battery
was at 7 %, charging over USB).

**Screen turn-off: works on hardware.** `A5XELTE KEYS: key=0 down` then `SWEET FB: display off`,
press again: `SWEET FB: display on`. No `display-off request ignored` line. So `a5fb_keep_on=1`
was the whole difference between main and dev.

**Wi-Fi: still dead, but the failure moved.** 532 accepted the late-DTO read
(`CMD53 rd f1 0x8000 rint=0x24: 512 bytes all received, DTO late; transfer accepted`), then:
- the three F1 block-mode retries failed with **no error line** — `w_cmd53_rdb` returned success
  but the EROM compare failed, i.e. block reads return different data, not nothing;
- `DMA read self-test failed 3 times (24 ok, 0 failed)`, PIO;
- the PIO firmware write kept only the first word again (`read 11223344 11223344 LOST`), one
  byte-mode read timed out with `got 0/64`, and `firmware verify failed at 0`.
Byte-mode reads keep working (the "bus fine" check), so the 50 MHz link is marginal for block
transfers and PIO writes on this boot. 533 (`533-a3xelte-wifi-block-mode-25mhz-fallback`) adds a
25 MHz default-speed retry for block mode, stays at 25 MHz when it works (DMA then carries the
firmware), and logs the first bytes of a failed EROM check so a corrupt read is visible. Kernel
run 49142752005 is building; boot 55 is the test (same cmdline as boot 54).

### Root cause found: the working Metal boots always ran `a3wifi_fifo32=1`
Boot 55 (`hwlogs/live-boot55-20261213-185754.txt`, 533) still fails, but its new diagnostic shows
the block read is not blank: `EROM check failed (0): read 0100f84b 0100f84b, want 0100f84b
0100f84b, rint 0x2c` — the first word matches at both 50 and 25 MHz and the transfer completes
(DTO set), so the data is duplicated/corrupted further in, not missing. That is the same failure
mode as the PIO writes that keep only their first 4-byte word, and it is an access-width problem,
not a clock problem.

`hwlogs/live-boot49/50/51` all ran with the boot argument **`a3wifi_fifo32=1`**; boots 54 and 55
(main) did not. That argument selects the paired 32-bit FIFO reads/writes (what Linux's dw_mmc
does); without it the driver uses one 64-bit pop/store, which on this host duplicates the first
half of every FIFO unit — exactly the "read 11223344 11223344" / duplicated block symptom. So the
Metal line's Wi-Fi never depended on the 64-bit path: every boot that joined the network
(boot 49, 50, 51) had the argument, and the port to `main` carried the code but not this boot
argument. The port bug is the missing argument (and the 64-bit default), not the driver.

Boot 56 image (same kernel as boot 55, 533) adds `a3wifi_fifo32=1` to the cmdline
(`out/b56-cmdline.txt`, image sha256 `e7772843…`). Waiting for the phone in TWRP to flash and
verify: `F1 block mode on`, `DMA read self-test ok`, `0419 RAM write CMD53 4-byte: ... ok`,
`firmware readback ok`, 4-way, `CONNECTED`. If it works, the next kernel patch makes fifo32 the
default on this board (and 531/532/533 get re-checked against it).

### Boot 56: Wi-Fi joins on main (the missing cmdline word was the whole bug)
Kernel 533 unchanged (sha256 `d994ad92…`), image `out/b56/boot-a2-xnu.img` sha256
`e7772843…` = boot 55's cmdline + `a3wifi_fifo32=1`, BOOT p10 written/read back, live capture
`hwlogs/live-boot56-20261213-190506.txt`:

    A3XELTE WIFI: F1 block mode on (2 KiB per CMD53), CLKDIV 0
    A3XELTE WIFI: DMA read self-test ok (2 transfers)
    A3XELTE WIFI: 0419 RAM write CMD53 4-byte: (0/0) read 11223344 55667788 ok
    A3XELTE WIFI: firmware written in 39 ms (9260 KB/s, 179 DMA transfers); verifying
    A3XELTE WIFI: firmware readback ok in 43 ms
    A3XELTE WIFI: 4-way 1/4, sending 2/4 | 4-way 3/4 ok (GTK found, id 1), sending 4/4
    A3XELTE WIFI: CONNECTED to "Telekom-5201e6" in 708 ms, -82 dBm; en0 link up

So the port's Wi-Fi bug was the **missing `a3wifi_fifo32=1`**, not a driver difference: with it,
block mode, DMA, the firmware download, the 4-way and the association all work exactly as on the
Metal line. 534 makes the paired 32-bit FIFO access the code default (the argument still overrides),
so this cannot be lost again by a cmdline. Boot 57 (534, cmdline without the argument) is the
verification of that default.

**DHCP is still missing, on main and on the Metal line alike.** Boot 56 keeps the link up and
sends DISCOVERs from 0.0.0.0:68 to 255.255.255.255:67 (`net: DHCP out 64 bytes ...`, 342-byte
frames) with no reply; the only RX is the router's broadcast `192.168.0.1:9431 -> 192.168.0.255`.
Boot 51 shows the same, plus two frames from another LAN host. So no unicast data frame has been
seen on either line: the 4-way unicast works (EAPOL), but data-plane unicast may be dropped (the
pairwise key install path `w_set_key(..., pairwise=true)` is the first suspect), or the router
ignores the broadcast DISCOVER. Next: log RX frames with no filter (source/dest MAC + ethertype)
and install/verify the pairwise key (index and algorithm from the 3/4 Key Data), then a DHCP
retry. Battery at boot 56: ~7 % at start, charging over USB.

### Open-hotspot join and the static-IP test (boot 56, while it runs)
Owner tried to join an open hotspot ("Samsung Galaxy_3524") and iOS said "unable to join the
network; this network is operating on channels in use by several other networks". The capture has
the reason:

    apple80211: wifid sets 20 (ASSOCIATE) ... : answered
    A3XELTE WIFI: joining "Samsung Galaxy_3524" (open, heard by the last scan, ...): set_ssid 0
    A3XELTE WIFI: event SET_SSID (0) status 3 reason 0 flags 0
    A3XELTE WIFI: not connected after 56 ms: link 0, keys 0, join -1, ...

status 3 is WLC_E_STATUS_NO_NETWORKS: the firmware's own all-channel join scan did not find an AP
the host scan had just reported. We sent only the SSID (`WLC_SET_SSID` with `wlc_ssid`), so the
firmware rescanned; the AP is on a crowded channel and iOS had warned about it. 536 sends the
`ssid_le + wl_assoc_params` form with the BSSID iOS asked for (or the scan result's) and the 2.4 GHz
channel as a 20 MHz chanspec (`chan | 0x1000`), which makes the firmware join that AP directly. The
same boot also cleared nothing before an open join: the RSN IE of the previous WPA2 network stayed
in the firmware ("wpaie" was only ever written for WPA2). 536 clears it for open joins and sets
`mfp` 0, as the donor does. Then it re-joined Telekom in 636 ms.

Owner also set a static IPv4 address (192.168.0.67): the log shows `net: en0 IPv4 192.168.0.67`
and then no traffic at all. Careful with that observation: patch 0473's trace prints IPv4/IPv6
frames, not ARP (ethertype 0x0806), so the absence of an ARP line does not prove the stack sent
nothing. The pairwise key install is right (`w_set_key(0, w_ptk + 32, ...)`, the TK, not the KCK)
and the group key decrypts broadcasts, so a key problem would hit unicast only. 535's raw channel-2
frame log (ethertype included) in the 536 build decides it after the next boot: an ARP or DHCP reply
in that list means the data path works and the router is not answering; nothing means unicast RX
(the pairwise key) is the problem.

Kernel run 49146381207 (534+535+536) is building; boot 57 keeps the boot 56 cmdline minus
`a3wifi_fifo32=1` (verifies 534's default) and should be tried on both the WPA2 network and the open
hotspot.

### Boot 58: pairwise-key address fix (537), diagnostics off, widget cap
- 537 (`wl_wsec_key_t` ea at 156, not 158; group key primary) and boot 58's cmdline
  (`out/b58-cmdline.txt`): no `a3usb`, `a3fbdump`, `net_trace`, `sweetsample`, `a3touchlog`;
  `a3top=0`, `a3widgetcap=5`; `a5log` kept so the ring can be read from TWRP. Kernel run
  49148668262 green (194 patches, kernel sha256 `7b03864e…`), image
  `out/b58/boot-a2-xnu.img` sha256 `0530ffc61048aeca344b0ca59ab61e964571041247df3c1d3366b08327432a81`,
  BOOT p10 written/read back, phone rebooted 2026-12-13 ~19:5x. No live capture (a3usb off).
- Open network evidence from boot 57 (before 537): joined "Samsung Galaxy_3524" in 79 ms with
  BSSID+channel, `net: DHCP in 352 bytes ... op 2 yiaddr 10.177.77.18`, `en0 IPv4 10.177.77.18`,
  Safari loaded a page. So the data path, broadcast and unicast RX work without encryption; the
  WPA2 failure was the pairwise key alone.
- Boot 57 measurements with the debug cmdline: settled home screen 11.7 swaps/s, 6.0 fps shown,
  copy 2.7-3.0 ms, present wait 15.4 ms; TOP all 440-506 % of 400 % with WebKit 208 %/kernel 128 %
  during Safari and WeatherWidget 45-61 % in its relaunch loop.
- Open: does 537 give WPA2 a lease; boot 58's fps/TOP without diagnostics; whether the widget cap
  actually holds (a3widgetcap=5). Read the ring from TWRP (`dd if=/dev/block/mmcblk0p20` +
  tools/a5xelte-log.py) after the run.

## SSH root on the iOS (2026-12-13, boot 58 kernel)

**Works on hardware: exec and interactive login.** The first claim (2026-12-13, before the PTY
fixes) was based on the exec channel only — that was premature; interactive `ssh` failed with
`PTY allocation request failed`. The final evidence below is a login shell with a prompt:

    # ssh -i ~/.ssh/id_ed25519 root@192.168.0.37          (real tty)
    echo SHELL_OK
    /bin/uname -a
    exit
    # SHELL_OK
    # Darwin iPhone 22.6.0 Darwin Kernel Version 22.6.0: ... runner:xnu-8796.141.3 iPad8,6
    # Connection to 192.168.0.37 closed.

    (also: ssh -tt root@... 'echo PTY_OK; /bin/uname -a' with a non-tty client)

`ls -l /`, `/bin/ps`, `uname` run over the same session. Wi-Fi on "Telekom-5201e6", DHCP
192.168.0.37.

Build: `.github/workflows/sshd.yml` -> `userland/a3xelte-sshd/build.sh`, final run 49172007722
(macos-15-intel): dropbear 2024.86 (`dropbear`, `dropbearkey`; pubkey auth only, no password
auth), dash 0.5.12, 11 minutils (`ls cp mv rm cat mkdir chmod ln kill killall uname`), launchctl
(Procursus rootful binpack), plus a diagnostic `ptytest` (artifact only). All arm64 iOS, 4 KiB
segalign, `codesign --pagesize 4096`; `verify_macho.py` enforces libSystem-only, iOS platform 2,
minos, 4 KiB section/segment layout and the signature page size.

Install: `tools/a3xelte-ios-sshd-inject.sh IMAGE STAGE PUBKEY` (or `--mnt` from
`tools/a3xelte-a4-root.sh` with `A3_SSHD_STAGE`/`A3_SSHD_PUBKEY`). Writes `/bin/dash` +
`/bin/sh -> dash`, the tools, `/usr/local/bin/dropbear{key}`, host keys, root `authorized_keys`,
`root ...:/var/root:/bin/sh` in both passwd files, `/etc/shells`, and the launchd job in
`/System/Library/LaunchDaemons/` plus the cached `/System/Library/xpc/launchd.plist`
(iOS launchd boots from the cache; the plist alone is not scheduled).

Failures found and fixed on the phone:
1. The first plist passed `-s -g`; dropbear 2024.86 only compiles those options in when password
   auth is enabled (ours is off), so it exited with `Invalid option -s`
   (`/private/var/log/dropbear.log`, boot ring `exec dropbear` x25).
2. dropbear's `-p 22` uses `getaddrinfo(NULL, "22", AI_PASSIVE)`, which blocked in the early-boot
   userland until the network was up: the pid file appeared at 22:43 for a 22:40 boot and the
   IPv4 port stayed closed until then. The job now runs through `/bin/dash -c` with
   `-p 0.0.0.0:22` and `>> /private/var/log/dropbear.log 2>&1`; SSH comes up ~3-4 min after boot.
3. `/bin/sh` (dash) crashed SIGSEGV with `pc 0` on the first command: `dash` imports `strchrnul`,
   which the iPhoneOS 26 SDK exports but the phone's 20H392 libSystem does not (grep of
   `out/ipsw/dyld/dyld_shared_cache_arm64*`: 0 hits). Dash now builds its own fallback
   (`ac_cv_func_strchrnul=no`); `tools/a3xelte-ios-symbol-audit.py` checks every undefined symbol
   against the phone's dyld cache (254 symbols, 0 missing).
4. Interactive PTY: dropbear was using the legacy `/dev/ptyXX` path because configure skips the
   `/dev/ptmx` file check when cross-compiling; on this devfs `/dev/ptyp0..8` open EAGAIN.
   `/dev/ptmx` works (`ptytest`: open 3, grantpt/unlockpt 0, `ptsname /dev/ttys000`, slave 4), so
   `localoptions.h` sets `USE_DEV_PTMX 1`. With that, `pty-req` was accepted but `ssh -tt host cmd`
   from a non-tty client still hung: OpenSSH sends CHANNEL_EOF immediately and dropbear's
   `bidir_fd = 0` really closed the pty master. Backported thingino PR #1821
   (`channel->bidir_fd = 1` in the pty parent); interactive login and `ssh -tt` both work now.

Host keys are kept when re-injecting an existing image, so rebuilding the userland no longer
invalidates `known_hosts`. Access is key-only (`DROPBEAR_SVR_PASSWORD_AUTH 0`); the phone side
authorizes `~/.ssh/id_ed25519.pub` from the PC. `/bin/head` etc. are not shipped (only the
listed tools). Transport is Wi-Fi en0; the USB CDC-ECM link is still raw frames with no ifnet.
The final userland was installed live over SSH (dropbear + dash replaced, daemon restarted via
launchd), so the phone's USERDATA already carries it across reboots. `out/a4/ios-root.img`
(sha256 `e7293cde…`) and `out/a4/userdata-boot27.img` (sha256 `1bc42f9f…`, seeded with the
phone's existing host keys through `A3_SSHD_HOSTKEYS`) were re-injected with the final artifact,
so flashing either one gives the same working SSH and the same host identity.
`out/a4/userdata-sshd-after2.img` predates the PTY fixes and was renamed `*-stale.img`; do not
push it.

## Service speed pass (2026-12-13, after the SSH work)

90 launchd jobs that serve hardware/features this port does not have (baseband,
camera/GPS, Apple ID/App Store, a second Apple device) or that were crash-looping
(Siri TTS, `assetsd`, Notes widget) are disabled with `launchctl disable system/<label>`;
the list and the undo are `tools/a3xelte-ios-disabled-services.txt` and
`tools/a3xelte-ios-services.sh enable`.  `dev/a3xelte-services.md` has the groups and what
stops working.  The state is in `/private/var/db/com.apple.xpc.launchd/disabled.plist` on
USERDATA; the boot cache is not edited.

Verified after a reboot (boot 58 kernel, Wi-Fi DHCP 192.168.0.37): SSH came back, none of the
90 labels has a PID in `launchctl list` (419 lines, was 512), `print-disabled system` shows 92.
`ps` after boot: `backboardd` ~35 %, SpringBoard ~7 %, `wifid` ~4 %; the SSH handshake child
30-40 %.  So the UI/compositor remains the cost; the pass removes background crash loops and
heat rather than raising the frame rate.  Kept: launchd/SpringBoard/backboardd/runningboardd/
logd/notifyd/configd/wifid/mDNSResponder/lockdownd/keybagd/securityd/installd/containermanagerd/
lsd/cfprefsd/mediaserverd, accessibility/HID/touch, Bluetooth and FairPlay.

## Management environment (2026-12-14, owner kept the current Dropbear)

**Already working:** PTY (`/dev/ptmx` + `/dev/ttysNNN`, interactive SSH), dash, the 11 minutils,
dropbear host-key login. No PTMX kernel change is needed. `sysctl -w` also works on the
DEVELOPMENT kernel without stripping `CTLFLAG_LOCKED` (`net.inet.ip.ttl: 64 -> 64` verified).

**Procursus rootful overlay** (`userland/a3xelte-sshd/procursus-*`, iOS 14/1700): nano 7.2,
less 643, tar/grep/sed/find/du/chown/sleep, plutil, uicache, uidisplay, uishoot, sysctl,
ifconfig/ipconfig/route/ping/nc, top, oslog, sftp-server, OpenSSH scp/sftp, xterm-256color, and
their non-system dylibs. Live-tested: `scp -O`, SFTP `scp`, `sftp put`; `nano`/`less`/`top`/
`plutil`/`uicache`/`ifconfig`/`ipconfig`/`ping`/`nc`/`sysctl`; `plutil` uses libplist syntax.
`/usr/bin/sbreload` is the wrapper `killall -TERM SpringBoard` (the Procursus binary lacks the
launchd stop entitlement; launchd restarts SpringBoard; PID changed).

**Owner decision:** the static-IP fallback and the new Dropbear build are dropped — the current
key-only Dropbear works. `-s -g`, `-K 30`, `scp` (Dropbear client), `com.a3xelte.netfallback`
and `en0-fallback.sh` are removed from the injector/build. The queued Intel `sshd` run was
abandoned (completed failure); no Apple-silicon runner was used and no new CI run is planned.

**Images (re-injected, current Dropbear):**
- `out/a4/ios-root.img` sha256 `35f0f90b6be12924cd31877244bdf6cb41546e4999203865af3d2ed5e87e03b0`
- `out/a4/userdata-boot27.img` sha256 `53605bf450e75a2b02b69a8afe72708e072eb73b43a7e9bf66dd440d10e1d2f7`
They contain the Procursus tools + dylibs, `/usr/libexec/sftp-server`, terminfo,
`/private/var/root/.profile`, the `sbreload` wrapper, and `com.a3xelte.sshd` with
`-F -E -r … -p 0.0.0.0:22` (no netfallback, no fallback script).

**60 Hz + logging (flashed 2026-12-14):** `xnu/a3xelte/526-...` defaults to 60. The final
BOOT is `out/b60/boot-a2-xnu.img` sha256
`31d53c362f948a41f7b671fb37fcdf9e2071f48884e1f226ca86f910b579e138` = boot 58 kernel +
`a3fb_cahz=60` and **`a5log` removed**. BOOT p10 written from TWRP and read back with that hash.
After boot, `kern.bootargs` has `a3fb_cahz=60` and no `a5log`; `ioreg` reports
`IOMFBDisplayRefresh` with `displayMinRefreshInterval` = `displayMaxRefreshInterval` = `71582788`
(2^32/60 = 60 Hz). The b59 image (`7c796f62…`) is superseded.

**Logging:** only the kernel console ring (`a5log`) is off, so the kernel no longer writes console
lines to SYSTEM p20. `logd` is kept (unified logs, crash `.ips`, `oslog`, SystemAppMigrator
diagnostics); after boot `logd` was the only logging daemon (2.2 %), `logd_helper`/`syslogd`/
`aslmanager`/`diagnosticd` were not running. No logging daemons were disabled.

**Live phone:** SSH is back at 192.168.0.37; `en0-fallback.sh` was removed (no job ever existed);
the 90 service disables and the management tools remain. The PC images do not carry the 90
service disables (reapply with `tools/a3xelte-ios-services.sh disable` after a flash).

**Brightness, idle screen-off and Auto-Lock (boot 61, flashed 2026-12-14 23:2x):** CI run
`49403907828` (xnu, macos-15-intel, DEVELOPMENT/A5XELTE, incremental) built kernel
`f3d5bc86d7377095cba388a3aff0ad031baeef7de1f1f6ee37de2267093b1a56`. Image
`out/b61/boot-a2-xnu.img` sha256 `6b3cca8682be680e377d54f461d9984ba7b57a199ad9118ec7e719ff37f5fb3c`
= boot 60 cmdline (`a3fb_cahz=60`, no `a5log`, no `a3idle=`); BOOT p10 written from TWRP and read
back with that hash, then `adb reboot` in the same step.

After boot (SSH up 60 s after `adb reboot`):
- **Identity works:** `hw.machine` = `hw.product` = `iPhone10,5` (patch `0214`). Owner: Control
  Center is "good for now, not crushed but not fully full screen".
- **Idle screen-off works:** patch `540` + `kern.a3xelte_idle`. The sync job
  `/usr/local/bin/a3xelte-idle-sync` (`com.a3xelte.idle`, LaunchDaemon, 20 s loop) read
  `AutoLockTimeout` from `com.apple.springboard.plist` and set 300; after writing 30 the job set
  30 (`/private/var/log/a3xelte-idle.log`: `120 -> 300`, `300 -> 30`) and the owner reports the
  screen turns off by itself. `killall cfprefsd` is needed after a direct `plutil` write, else
  cfprefsd writes its cached value back (observed: 30 reverted to 300).
- **Brightness still does not work:** the Settings slider moves but the panel does not change;
  the Control Center slider is not draggable at all (owner report). The 538 swap-record path
  shows no visible effect, and there is no kernel console on the phone (`sysctl kern.msgbuf` is
  empty; `a5log` is off), so the failure cannot be told apart by inspection.

The sync job and `com.a3xelte.idle` are installed **live** in the phone's rootfs and in
`System/Library/xpc/launchd.plist` (launchd only loads jobs from that cache); the injector
(`tools/a3xelte-sshd-inject.sh`) installs both too, plus `tools/a3xelte-idle-sync.sh`. Commit
`60e17be`. The 90 service disables are still absent on this boot.

**Next (one flash):** patch `541` adds `kern.a3xelte_dim` (int, 0..256, -1 = follow the swap
record) and `kern.a3xelte_fbstat` (string: swap count, last dim, SPLC selector 66/67 call counts,
and the last 16 swap-record bytes starting at 0x2e0 — the valid byte 0x2e7 is index 7, the double
factor 0x2ec..0x2f3 is index 12..19). CI run `49408879421` (commit `5a5dc40`) builds it; a
background job downloads it and makes `out/b62/boot-a2-xnu.img` with the same cmdline. Then:
1. `sysctl -w kern.a3xelte_dim=64` — if the panel dims, `present()` scaling works and only the
   slider value is missing; if not, the CPU copy path or `fPixels` is wrong.
2. `sysctl kern.a3xelte_fbstat` before/after dragging the Settings slider — `splc_set` > 0 means
   selector 66 is the real path (parse its struct/level from `arg`), unchanged counters mean the
   record bytes must be re-derived (index 7/12 above).
