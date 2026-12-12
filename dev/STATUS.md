# STATUS

States: `not started` / `code written` / `works in QEMU` / `works on hardware`.
`works on hardware` requires a log in `hwlogs/` captured by the phone owner. No exceptions.
A passing self-test on synthetic data is **not** hardware evidence.

Current milestone: **M0 (Setup) complete** (2026-12-08). The project is now a fork of ios-a5xelte
(branch `main`, see `dev/a3xelte-port-plan.md`). A1 done on hardware, including hang → watchdog → TWRP. A2: XNU entry marker seen on hardware.
Upstream A5 claims are **not** evidence for this phone; only `hwlogs/` from our SM-A310F counts here.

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
PosterBoard root cause (symbolized from the .symbols file): trap in `-[PBFWallpaperPublisher
activateWithSelectedLockPath:selectedHomePath:activeLockPath:activeHomePath:recentlyChanged:]` +0x344, called from
`PBFPosterExtensionDataStoreXPCServiceGlue posterExtensionDataStore:didInitializeWithSwitcherConfiguration:` -
the data store comes up with no posters. Only WeatherPoster (an app plugin) is ever exec'd. The LaunchServices
store in `out/a4/userdata-boot24.img` (`.../InternalDaemon/029010E8-…/Library/Caches/com.apple.LaunchServices-4035-v2.csstore`)
has WeatherPoster and com.apple.posterkit.provider but none of the framework poster extensions (CollectionsPoster,
Emoji/Gradient/Unity/Pride, PhotosPosterProvider) nor PaperBoard's LegacyPoster; some system-app plugins are in
(WorldClockWidget, PhotosPicker), others not (PhotosReliveWidget). Registration looks incomplete (resets during the
LS rebuild?). Next: delete the csstore files on USERDATA so lsd rebuilds, and let one boot run 30+ min without reset.
2026-12-09 owner: "port the full metal and working wifi stack using the a5 resources ... we should not be behind
the a5 on any front". Done (code, not on hardware): `0339`-`0412` = A5 donor kernel patches 0147-0226 + 0214 ported
onto the A3 series (fuzzy context, 0215 present-bands hand-ported to 720x1280); skipped as A3-ahead/A5-only: 0167,
0195/0196/0205, 0197/0198/0208, 0207, 0227. Full 230-patch series verified from clean xnu-8796.141.3. Kernel CI
run 48422437072 (started). 0338-only kernel run 48420375502 green (not flashed). The A5 never had Wi-Fi (ours is
from herolte and further). Metal userland: `.github/workflows/ios-userland.yml` (run 48420722424) builds
`userland/a5mali-metal`; the donor compiler package (`userland/a5xelte-air-translation/ios/prepare_package.py`)
also needs Mesa 26.2.4 for iOS (`build_midgard_ios.py`), metal2vulkan + SPIRV-Tools for iOS and the A5's private
on-device pipeline captures 602-606 (not in git) - regenerate on the A3. Plan in `dev/a3xelte-metal.md`; install
the bundle onto USERDATA from the PC (push tool) instead of the donor's in-kernel payload.
Boot 28 plan: kernel 48422437072, boot 27 cmdline (Metal discovery off), USERDATA with LaunchServices csstore files
and PRBPosterExtensionDataStore renamed (`*.bak-boot27`, script in the session scratchpad: pull, rename, fsck, push).
Port redone (commit b0555f0, kernel run 48425149915 green): zero-context donor hunks had been placed by A5 line
numbers; now regenerated with context from the A5 tree rebuilt by the donor's own apply method. PosterBoard fix on
USERDATA (pushed 2026-12-09 23:5x, 5 blocks): boot 27b (`hwlogs/live-boot27b-posterfix-*`): all framework poster
extensions now exec, wallpapers selectable, a colour (Gradient) wallpaper works (owner); photo/emoji/weather posters
do not show: CollectionsPoster/EmojiPoster/WeatherPoster `extension check-in timeout`, assetsd/PosterBoard/AegirPoster
abort on an uncaught exception from a main-queue block (reason not captured: the donor stderr tee needs `a5uidiag=1`).
Boot 28 (kernel 48425149915, BOOT `dc143007…`, boot 27 cmdline): 0338: PMU alive (res_state 0x0fcefd77 after
min=max), CMD53 write to SDIO core +0x24 lost (0x5a5a00f0 -> read 0x20000000). `0414`: CMD52 byte-write path, tested
on SDIO core intmask +0x28, used when CMD53 writes are lost. Boot 29: + `a5uidiag=1`.
Boot 29 (kernel 48430455641, + `a5uidiag=1`; Wi-Fi lines only in the SYSTEM log, `hwlogs/boot29-sys/`):
CMD53 writes to SDIO core hostintmask/intmask lost, CMD52 lands (minus read-only bits); 0414's exact-readback test
kept CMD53. assetsd: `assetsd requires TCCPhotosService access` (tccd: "Failed to issue Sandbox Extension for
kTCCServicePhotos") - the photo/Collections posters need assetsd; colour wallpapers work. The A5 never fixed this
either (its 0244/0246 reviews still show it). `0415` logs TCC issue refusals, `0416` picks CMD52 when the register
changes. Boot 30 (kernel 48433874475, `a3wdt_max=1200`): with CMD52 SOCRAM/D11 RESET_CTL clear for the first time;
wrapper IOCTL then reads 0 (byte writes seem to become 32-bit writes, last byte wins) and the second reset hangs the
backplane. TCC: issue arrives as type 0 flags 0 (ABI differs from 0202). `0417`: CMD52 bytes written 3..0; raw TCC
issue args logged. Kernel run 48435128938 -> boot 31.
**Every unattended boot now uses `a3wdt_max` (20 min; the phone overheats in iOS) so it returns to TWRP alone.**

Metal userland (`ios-userland.yml`, Intel runner): provider, spirv-val built; Mesa iOS Midgard compilers built;
host Mesa with the recreated A5 `a5_t720_copy_shader` target + plugin, and metal2vulkan (Rust 1.98, generated
lock file) in progress. Pipeline captures: iOS and QuartzCore metallib are byte-identical to the A5's, so
`tools/a3xelte-qc-captures.py` regenerates 0185/0186/0187/0204 byte-exactly (SHA pins match, verified constant
contract). 0189/0198 (603-605) contents are fixed by their validators but the file layout differs (unknown extra
field); use content checks there - the downstream SPIR-V/Midgard pins still prove the result. Remaining for full
Metal: registry inputs (blur/misc/path/raw204/ds4 manifests, generic receipts) + extracted QuartzCore image, then
`tools/a5mali-compiled-registry.py`, plugin with registry, compiler package, kernel payload via
`tools/a5xelte-metal-bundle-embed.py` (installs pre-launchd, no root needed on the PC).
2026-12-10 01:40: `ios-userland` run 48439115331 all green (provider, spirv-val, metal2vulkan iOS, Mesa
Midgard iOS + A5MaliMetal plugin without registry). Local private pipeline (`out/host-tools`, outputs in
`~/a3xelte-private`, never in git - the repo is public): 602-606 receipts reproduce the A5 native pins, blur 9/9,
`tools/a3xelte-dsc-extract.py` QuartzCore image, registry 16 profiles (sha 4c52073d). Open: how the Apple-derived
registry reaches the iOS plugin build (owner decision: encrypted CI artifact / local Mach-O link / private repo);
misc/path/raw204/ds4 families; compiler package; kernel payload. Phone left USB at ~01:16 after boot 30 returned to
TWRP (probably battery); boot 31 (kernel 48435128938, 0417) ready.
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

## Handoff 2026-12-10 (boots 42-43, patches 0434-0441)
- Boot 42: GPU PLL 800 MHz, GPU DVFS + BUCK4 per step, GPU idle core power-off, CPU BUCK2 per step all worked. Wi-Fi 40-byte firmware tail DMA (0x59540) still times out (rint 0x1c, IDSTS 0, des0 still owned).
- Boot 43 (0439 off-screen default layer surface): tile-by-tile drawing on the live panel gone. ~6 fps when active.
  It panicked after ~9 min: kmem_alloc(io_submap) KERN_NO_SPACE, caused by ml_io_map on every PMIC bus use (0435/0436 voltage writes). Fixed in 0441 (map once).
- 0438 (Linux BMOD PBL 1) did not fix the Wi-Fi tail. 0440 adds a register trace (XWT lines) for DMA below 64 bytes; diff it against hwlogs/linux-wtrace2/wtrace/raw.txt (Linux tail sequence at line ~128700).
- 0440 also adds a GPU wake boost: first frames after idle ran at 160 MHz (15-71 ms per draw).
- Kernel with 0434-0441: CI run 48588231994 (not yet flashed). Next boot = boot 44 with the boot 42 cmdline.
- Speed: per draw ~2.4 ms kernel submit + ~2 ms plugin vs 0.3-0.8 ms GPU work. Next big task: one job chain per render pass:
  - per-draw 256 KiB arenas under one shared FBD/tiler heap;
  - vertex/tiler jobs chained;
  - one preload and one fragment job;
  - kernel job window larger than A5NativeJobBytes.
  Encoder: userland/a5xelte-air-translation/families/runtime_misc_encode.c. Submit: A5MaliMetalAPI.m ~line 2063.
- Blurs are still wrong on screen though passes 100/103 report success. Plan: read back blur source/destination to files and compare with a CPU reference.

## Handoff 2026-12-10 (boot 44, patches 0442-0450: overhaul for the next boot)
- Boot 44 (kernel 0434-0441, run 48588231994, BOOT `92bb708f…`, `hwlogs/live-boot44-20261210-192534.txt`):
  SpringBoard up, no panic in ~9,800 lines, GPU idle power-off works, Wi-Fi XWT trace captured.
  Measured: backboardd 66 draws in 884 ms; GPU 1-19 % busy, CPU 1500 MHz at 90-100 %; 58 of 101
  batches had one draw (4 surface windows -> remap -> epoch bump -> batch ends); 256 KiB copied
  three times per draw; whole-surface clean/flush per batch. launchd respawned fairplayd.H2 95,
  bluetoothd 95, wifip2pd 87 times (604 xpcproxy execs). PosterBoard surface creates fail
  (`create id 0 0x0 … keys 8 -> 0xe00002bd`) -> Metal import rejected -> pink wallpapers.
  AegirPoster aborted 90 times (sig 6), right after an unhandled IOSurface selector 40.
- Patches (committed, not built; every one has an off switch):
  - 0442 render-pass merging (a5pass), 0443 blur dump (a5blurdump, tools/a3xelte-blurdump.py),
    0444 Wi-Fi IDMAC as Linux (a3wifi_idmac), 0445 payload with the 0442 plugin.
  - 0446 Wi-Fi block-mode padding of firmware, NVRAM and F2 frames (a3wifi_pad64).
  - 0447 32 GPU surface windows + LRU eviction + NoEvict query (a5windows); per-surface cache
    state (a5cache).
  - 0448 in-place jobs: job region mapped into the client, no 256 KiB copies (a5inplace; needs a5pass).
  - 0449 IOSurface number keys from OSNumber/OSData/OSString; logs the keys of a failed create and
    the first 48 unhandled selectors (diagnostics only, no switch needed).
  - 0450 installer picks trimmed or full launchd cache (a3jobtrim, default 1).
- Plugin (userland/a5mali-metal, not yet built on CI): maps the job region and encodes straight
  into block k; 64-surface/16-buffer span cache per epoch; NoEvict query instead of ending the
  batch. Local gcc+ASan tests: test_native_batch, test_native_pass, test_native_inplace PASS.
  It runs only the old paths unless the kernel advertises A5NativeWindowCapability/InPlaceCapability.
- Embed tool: `--trim-job PLIST` (repeat) keeps launchd-full.plist for a3jobtrim=0. Tested with the
  0445 plugin: real installer preflight PASS (host compile of the actual installer).
- No local kernel compile (no clang). Build order still to do (owner approves CI first):
  1. ios-userland.yml on macos-15-intel -> ios-midgard-plugin artifact. **Started (owner OK):
     run 48627757565 at 2cebf8b**; spirv-val done, the others got runners late (Intel queue). Only
     midgard-and-plugin is needed. Last known plugin inputs: scratch dirs are lost with the session,
     so download the artifact again and check it against its SHA256SUMS.
  2. regenerate the payload with that plugin plus `--trim-job` for com.apple.bluetoothd.plist,
     com.apple.fairplayd.H2.plist, com.apple.wifip2pd.plist -> patch 0451 (payload).
  3. one xnu.yml run with 0442-0451 -> boot 45 with the boot 44 cmdline.
- Payload inputs copied to out/payload-inputs (git-ignored: fakeroot launchd cache, comp2, and a
  trimmed payload built with the 0445 plugin as a kernel-only fallback). Payload command for step 2 (S = out/payload-inputs, X = xnu tree
  at 0450): `python3 tools/a5xelte-metal-bundle-embed.py <bundle> <out.inc> --probe <probe>
  --launch-plist userland/a5mali-metal/StockMetalPlugin/probe-launchdaemon.plist --launchd-cache
  $S/fakeroot/System/Library/xpc/launchd.plist --compiler-dir $S/comp2 --installer-source
  $X/bsd/kern/a5xelte_metal_bundle_installer.inc --trim-job /System/Library/LaunchDaemons/com.apple.bluetoothd.plist
  --trim-job /System/Library/LaunchDaemons/com.apple.fairplayd.H2.plist --trim-job
  /System/Library/LaunchDaemons/com.apple.wifip2pd.plist`; copy the .inc to
  bsd/kern/A5XELTEMetalBundlePayload.inc and diff it into 0451. Ask the owner before the xnu.yml run
  (macos-15-intel only, never Apple silicon).
- Runner options discussed: Intel queue can stall for an hour+. Owner is considering a self-hosted
  runner (2015 MacBook Pro with OpenCore Legacy Patcher + Sequoia + Xcode 26.3, the CI toolchain;
  or a macOS VM). Not set up.
- 2026-12-10 20:50: userland run 48627757565 green; ios-midgard-plugin downloaded to out/plugin-48627757565
  (SHA256SUMS ok). Payload regenerated with it plus the three --trim-job entries -> patch 0451 (commit 696cfae;
  applies on 0445+0446-0450, verified with git apply --check). Kernel: xnu.yml run 48632680348 (macos-15-intel,
  0442-0451) started. Next: when green, build boot 45 with the boot 44 cmdline, flash BOOT p10, read the USB log live.
- Kernel run 48632680348 green (0442-0451), kernel sha256 `7a6da9f9…` in out/k451. Boot 45 image built in out/b45 with
  the boot 44 cmdline (out/b45/cmdline.txt; a5pass/a5inplace/a5windows/a5cache/a3jobtrim default on): BOOT sha256
  `f811873f…`. Not written yet: phone was not on adb (only an unrelated tablet).
- Boot 45 (BOOT `f811873f…`, kernel run 48632680348 = 0442-0451, boot 44 cmdline; `hwlogs/live-boot45-20261210-210806.txt`):
  in-place job region mapped (2048 KiB); render passes merged (2-4 draws per pass, status 0); FB up to 10.0 fps under
  touch (boot 44 peak 10.1), avg copy 4.7-5.3 ms. Wi-Fi firmware now runs (SDIO irq, join sent, keys set) but link 0 after
  22 s, DISASSOC reason 8 (live log starts after the download, so 0444 vs 0446 not yet attributed).
  After ~3 min of use: GPU job hung, `AS1 fault snapshot reason=job-still-active js_status=0x51 js_head=0x18100000`
  (Mali 0x51 = INSTR_INVALID_ENC), batch status 5, "uncertain job; AS1 resources pinned until reboot"; plugin quarantined
  storage -> every command buffer threw -> backboardd and SpringBoard sig 6, SpringBoard re-exec'd. Preceded by dynamic
  shader uploads (fixed_frag_lph_cph). Guess (unverified): stale CPU-cached shader/job bytes seen by the GPU with 0447
  a5cache=1 or 0448 in-place (no kernel copy). Test without a rebuild: cmdline + a5cache=0, then a5inplace=0.
- Boot 45 SYSTEM ring pulled (`hwlogs/boot45-sys/system_log.txt`, read only). **Wi-Fi firmware loads on hardware**: written
  in 39 ms (179 DMA transfers), readback ok, ARM released, HT clock, F2 ready, firmware 7.119.13 banner, scan: 6 APs;
  join (WPA2-PSK): AUTH/JOIN/SET_SSID status 0, pairwise + group key installed, but never link up (no LINK up / ASSOC
  event), 22 s timeout -> DISASSOC reason 8. Open: why the firmware never reports link after the host 4-way.
- Boot 46 written 2026-12-10 21:16: BOOT `18896516…` = boot 45 kernel, cmdline + `a5cache=0` (tests the GPU hang theory).
- Boot 46 (`hwlogs/live-boot46-20261210-211459.txt`, a5cache=0): same GPU failure after a few minutes of use:
  `pass: draw 1 of 8 incomplete: vertex 00000000 tiler 00000001`, status 5, AS1 pinned, plugin quarantine,
  backboardd exceptions. So a5cache is not the cause. A finished tiler job after an unrun vertex job (boot 46) and
  INSTR_INVALID_ENC at the in-place region start 0x18100000 (boot 45) both fit job/shader bytes rewritten
  while the GPU still uses them, i.e. in-place block reuse in the plugin (guess, unverified).
- 0452 (commit d931d70, not built): Wi-Fi link taken as up after a good 4-way 3/4; log frames on SDPCM channel != 0-2.
- Boot 47 image built: out/b47, boot 45 cmdline + `a5inplace=0` (tests the in-place theory).
- Boot 46 SYSTEM ring: `hwlogs/boot46-sys/`. Boot 47 (`hwlogs/live-boot47-20261210-212011.txt`, BOOT `aa29b427…`,
  a5inplace=0): GPU failed within the first minute: `fault snapshot slot=0 js_status=0x59 (TILE_RANGE_FAULT)
  js_head=0x181c0000` = fragment job of a clear (profile 0) in job block 7, item 8 of 8; just before it a pass on a
  small surface (tiles 0,0..3,3) and a `fragbound` shrink. So in-place (0448) is not the cause; the common factor of
  boots 45-47 is multi-block batches (0442 blocks 1-7). Code read: one AS1 owner (backboardd), batch under the device
  lock, encoders memset the whole block - no cross-process/thread clobbering. Suspects: fragment bounds written per
  block (a5g3d_native_write_bounds with base) or block-k encodings.
- Boot 48 image (out/b48): boot 45 cmdline + `a5pass=0` (one block, no merging, no in-place).
- Boot 48 (`hwlogs/live-boot48-20261210-212432.txt`, BOOT `4428736b…`, a5pass=0): owner "crazy slow". Cause: CPU governor
  read BUCK2 1312.5 mV, outside its 1287.5-1300 mV window, so it capped the CPU at 800 MHz (100 % load); FB 0.3-0.7 fps.
  No GPU fault so far. Fix 0453 (accept 1287.5-1350 mV), not built.
- 2026-12-11 overhaul batch (code only, nothing built or run yet). Owner asked for one complete fix set aimed at a
  smooth Metal UI instead of fix-per-boot rounds. Frame-budget analysis of boot 45 (88-draw frame 193-216 ms): kernel
  submit ~55 % (GPU waits at 160 MHz, IOSleep(1) wakes 1-3 ms late, 256 KiB cleans), plugin encode ~32 %, uploads ~11 %;
  CoreAnimation waited for "scheduled" on every frame, which was only reported after the GPU finished (lockstep on one
  core of four). Kernel patches (series, applied in order on the 0453 tree, result identical to the work tree):
  0454 0x0 IOSurface gets a page (pink wallpaper selector); 0455 clear validated only for the block holding its FBD
  (boot 47 TILE_RANGE_FAULT cause, confirmed by code); 0456 GPU job waits on Mali JOB/MMU interrupts (INTID 314/315,
  `a3gpu_irq=0` off); 0457 GPU at the top DVFS step while in use (`a3gpu_floor=0` off); 0458 one shared 4 MiB tiler heap
  at GPU VA 0x1c000000 instead of 64 KiB per block shared by up to 8 merged draws (suspected boot 45/46 hang cause,
  not proven; `a3gpu_heap=0` off); 0459 producer fence: selector 21 counts pending GPU writes per IOSurface, vsync
  present holds a swap until its layers are done (500 ms stale limit; `a3fence=0` off); 0460 one A5BLURS summary line
  per blur-stage surface (row dumps were lost in the log path, so the blur/dock-colour bug is not diagnosed yet);
  0461 Wi-Fi acknowledges every enabled SDIO source (boot 48: 49141 interrupts in 10 s for 50 frames); 0463 GPU queue
  admission woken by the releaser instead of IOSleep(1). Plugin (needs an ios-userland run, then a new payload patch):
  early "scheduled" with the fence, clear ABI check, misc encoder no longer zeroes the 64 KiB tiler heap per draw
  (0462); host test test_native_chain updated and passing locally. tools/a3xelte-blurdump.py tolerates cut lines.
  Next: ios-userland run -> regenerate payload (new 0464) -> one xnu.yml run -> boot 49 with the boot 45 cmdline.

- Boot 49 (2026-12-11; plugin run 48740262607, xnu.yml run 48741215329, kernel 0464 sha256 59439a93…,
  boot image out/b49/boot-a2-xnu.img sha256 5c82ca52…, boot 45 cmdline). Log hwlogs/live-boot49-*.txt.
  Working on hardware: CPU 1495 MHz (0453), Wi-Fi joins in 718 ms, 0456 GPU job IRQ (14 ms job slept 13.97 ms),
  0457 clock floor (800 MHz), 0458 4 MiB tiler heap, 0459 fence/early scheduled. No GPU faults.
  Before the crash: 2-10 fps (peak 10.1), backboardd CBs 22-65 ms execute, a 3-draw pass 119 ms.
  User report: screen blinks, unusable, at most ~1 fps.
  Failures found:
  1. backboardd SIGSEGV in -[A5MaliSharedReadBuffer readBytesForSubmission:] (sharedTransfer memcpy) from
     encodeCompiledMiscDraw block_invoke_2 (buffer-texture snapshot, A5MaliMetalAPI.m ~1879); far = end of an
     80 KiB mapping. The early "scheduled" (0459) lets QuartzCore release CPU-alias (Shared/no-copy) memory
     before the backend snapshots it at execution. The old comment in -commit had warned about this half.
  2. After the restart every CB fails e00002bd: vm_page_find_contiguous(num=142) (the 0x8e000 AS1 table
     block, grown by 0458) and num=512 (2 MiB job region) fail 1816 times, ~100 ms per scan, so each frame
     costs ~200 ms and errors -> blinking. Contiguous allocations must be reserved once at boot and reused.
  3. Wi-Fi SDIO IRQ storm worse after 0461: 392702 interrupts in 10 s (boot 48: 49141). Acking INTSTATUS
     does not drop the in-band DAT1 interrupt; w_idle re-arms immediately.
  Fix batch after boot 49 (not built yet):
  - 0465 kernel: contiguous AS1 tables/job region and the tiler heap reserved once at GPU service start
    and reused by every AS1 owner; a create while AS1 is owned fails at once ("0465 AS1 pool reserved").
  - 0466 kernel: Wi-Fi SDIO line masked at the GIC (new a5xelte_irq_mask) except while the service
    thread sleeps; CTRL INT_ENABLE also passes IDMAC interrupts that INTMASK cannot mask.
  - 0467 kernel: "G3D 0467 profile cost" every 5 s: top ten profiles by GPU time, geometry vs fragment.
  - 0468 plugin: -commit copies every Shared buffer the command buffer reads before the early
    "scheduled" (none if another command buffer writes it, or over 16 MiB: then no early scheduled);
    execution reads the copies (per-thread table in sharedTransfer). Needs ios-userland, then a
    payload patch (0468), then xnu.yml.

- Boot 50 (2026-12-11; plugin run 48753940138, xnu.yml run 48754695311, kernel 0468, image out/b50/boot-a2-xnu.img
  sha256 104dbdad…, boot 49 cmdline). Log hwlogs/live-boot50-*.txt.
  Confirmed: "0465 AS1 pool reserved" (tables, 2 MiB jobs, 4 MiB heap); Wi-Fi 34 SDIO interrupts in 10 s for 45 frames
  (boot 49: 392702); no backboardd/SpringBoard crash. Settled home screen: ~10 fps, backboardd CBs 11-14 ms total
  (execute 8-10 ms), GPU busy 1-5% (0467); fragment time dominates, geometry ~1 ms; occasional 50-120 ms passes.
  New limit: CPU 100% at 1500 MHz. SpringBoard has many running threads; widget extensions are killed for check-in
  timeout and relaunched (WeatherWidget again with a new pid); Spotlight calls AppleKeyStore sel 17
  (kAKSGetDeviceState) ~20k times, each logged by SweetKeyStore.cpp.
  Control Center: the screen froze while the phone compiled new shaders (metal2vulkan/midgard-generic602,
  5-74 s per stage under full CPU); it opened after ~1 min and closing needed further compiles.
  The compiled cache persists across boots (/private/var/tmp/a5mali-shader-compiled).
  Next batch (not started): pull the USERDATA shader cache in TWRP (tools/a3xelte-pull-userdata.sh, base
  out/a4/userdata-boot27.img) and embed every publication (--compiled-stage/--compiled-request);
  non-blocking pipeline compile (skip the layer until ready); rate-limit the AKS log and find why Spotlight
  polls device state; stop the widget relaunch loop.

## Handoff 2026-12-12 (boot 51: frame pacing, 30 fps path, Wi-Fi evidence)
Goal set by the owner: 30 fps on the full Metal SpringBoard, and a stable Wi-Fi link that can be
chosen and joined from iOS. Boot 50 measured 9.9 fps on the settled home screen with backboardd
command buffers of 11-14 ms for 10 draws and the GPU busy 1%: the limit is CPU/timer pacing, not
the GPU. New patches (all opt-out boot args, plugin payload unchanged at 0468):
- `0469` SweetFramebuffer: `mach_timer_coalescing_enabled = FALSE` (`a3fb_tcoal=1` keeps it) and
  `IOMFBDisplayRefresh` at 120 Hz (`a3fb_cahz=N`, 0 leaves it out), ported from herolte 0323
  (Scion/S9+). CoreAnimation timers are otherwise allowed to fire up to 100 ms late, which matches
  boot 50's 100.8 ms frame interval exactly. Expect `A3XELTE FB: timer coalescing off; CoreAnimation told 120 Hz`.
- `0470` sweet_sample: `A5XELTE TOP 10s:` lists the ten busiest processes every `a3top` seconds
  (default 10, 0 off), and WidgetKit extensions are capped at `a3widgetcap=30` percent of one core
  (herolte 0324) so the check-in-timeout relaunch loop cannot starve the window server.
- `0471` GPU: the per-draw `A5XELTE G3D: fence=` line is said for the first 64 submissions, then
  every 4096th (incomplete always; `a5g3dverbose=1` for all). The 0467 five-second summary stays.
- `0472` AppleKeyStore: each caller/selector is said twice, then every 1024th (`a5akslog=1` for all);
  Spotlight's selector-17 polling no longer writes tens of thousands of lines.
- `0473` Wi-Fi/net: the first 24 BOOTP frames either way (ports 67/68, op, offered address) and every
  change of en0's IPv4 address are logged (`a3netdhcp=0` off). Apple80211 sets of type 383 (4104
  bytes) and gets of 387 (37 bytes) from configd, refused by the donor table, are recorded with the
  first bytes of a set so they can be identified. Boot 50 did join `Telekom-5201e6` in 763 ms and
  bring en0 up; DHCP/IP was not visible in the log.
Boot 51 cmdline (out/b51) = boot 50 minus `sweetsample=... a5uidiag=1 a3fbdump=60 a5fb_perf=1`.
The dynamic shader cache from boot 50 (`/private/var/tmp/a5mali-shader-compiled`) stays valid
because the payload is unchanged, so boot 51 should not repeat the 40 s `fixed_frag_lph_cph`
compile. Untouched: USERDATA p23, SYSTEM p20, RECOVERY p11, EFS. Only BOOT p10 is written.
Build: xnu.yml on branch `dev` with 0469-0473; no ios-userland run. Open after boot 51: TOP's top
consumer, whether DHCP gets an address (`net: en0 IPv4 ...`), the first `A5XELTE FB:` swap rate,
and whether Settings lists and joins networks (wifid's scan/join requests and 383/387 contents).
Boot 51 built 2026-12-12: xnu.yml run 49023073956 on `dev` (0469-0474, 291 patches) green,
kernel sha256 `ce35bba2…`, image `out/b51/boot-a2-xnu.img` sha256 `c5e3691e…` (27,688,976 bytes,
cmdline in `out/b51/cmdline.txt`). Not flashed yet. Check after boot: `A3XELTE FB: timer coalescing off;
CoreAnimation told 120 Hz`, the first `A5XELTE FB: swaps=… elapsed_ms=…` rate, `A5XELTE TOP 10s:` and
`A5XELTE CAP:` lines, `net: en0 IPv4 …` / `net: DHCP …`, and wifid's scan/join lines for Settings.

## Boot 51 result (2026-12-12) and boot 52 (0475)
Boot 51 was flashed and captured (`hwlogs/live-boot51-20261212-214452.txt`; the USB logger
re-streamed the ring three times, so the file repeats one boot). It was **not usable**: the home
screen appeared, then SpringBoard and backboardd aborted ~10 s later. The on-phone crash reports
(pulled read only, private, not in git) say SIGABRT code 6: backboardd on
`com.apple.coreanimation.mtl_dealloc`, SpringBoard on the main thread through
`CFRunLoopRunSpecific` -> `objc_exception_rethrow`. The heap scan in the kernel log has the
reason: `*** Terminating app due to uncaught exception 'NSInternalInconsistencyException',
reason: 'storage quarantined after failed GPU work'` (the A5MaliMetal frames are the throw stack).
Chain: at ~48 s a 4-draw pass returned `status 5` (`AS1 fault snapshot reason=job-still-active
js_status=0x51`), the kernel poisoned the GPU queue for the rest of the boot, the plugin
quarantined the pass's surface, and the next CPU/run-loop access to it threw.
The 10 ms job-slot wait after the completion IRQ is the trigger: the profile summary shows
fragment jobs up to 62.7 ms, so a long job is still active when the slot is sampled.

The rest of boot 51: Wi-Fi joined `Telekom-5201e6` in 726 ms (-69 dBm), 4-bit 50 MHz, firmware/DMA
fine; `set 383` (4104 bytes: 8-byte version/length + XML plist) and `get 387` (37 bytes) were
refused; 0474's `set_scan` fix is not reached because iOS 16.7 uses 383. DHCP sent 24 DISCOVERs
(and filled the 24-frame trace cap) and logged no reply; en0 self-assigned 169.254.160.125.
Settled home screen 9.3-10 fps; the 24 fps window after the crash was CPU presentation after the
GPU queue died, not GPU rendering. Spotlight was the top consumer (141-153% of a core).

Boot 52 = **0475** (`xnu/a3xelte/0475-…`): the job-slot wait is 100 ms and a still-busy slot is
accepted when the job header says complete with no terminal fault bit (no more queue poisoning for
a job that finished); set 383 runs a full-channel scan and logs its whole plist once; the DHCP trace
cap is 64 so a late reply (or a VLAN-tagged frame, visible with `net_trace`) is logged; Spotlight
can be capped with `a3spotcap=N` (boot 52 cmdline `a3spotcap=10 net_trace=64`). The plugin's
quarantine throw is also made non-fatal in the source (`A5MaliResourceDependencies.m`: a CPU access
to quarantined storage and a terminal `failTicket` no longer raise), but the payload is unchanged
until an ios-userland run, so boot 52 does not carry it. Open after boot 52: no `uncertain job`
line, the first `A5XELTE FB:` rate with Spotlight capped, the `scan request 383` plist text, and any
`net: DHCP in` / `net_trace` RX line.
Boot 52 built 2026-12-12: xnu.yml run 49027770893 on `dev` (0475, 292 patches) green, kernel
sha256 `c36693ad…`, image `out/b52/boot-a2-xnu.img` sha256 `db239b9c…` (27,688,976 bytes; cmdline
in `out/b52/cmdline.txt`). It was flashed the same day (BOOT p10 write + readback `db239b9c…`) after
the phone came back on USB; the build itself ran while the phone was off USB (TWRP had reported
vbat 3.14 V / gauge 0% before the pull finished). The plugin fix is in `dev` (ios-userland run
49027806253 green) but its payload is not in this kernel; the next payload rebuild (0468 -> 0476)
carries it.
Boot 52 flashed 2026-12-12 (BOOT p10 write + readback `db239b9c…`; phone back on USB, battery
33% / 3.98 V charging). The USB console capture is waiting for the next boot
(`hwlogs/live-boot52-*.txt`); only BOOT p10 was written.

## Handoff 2026-12-12 (stop after flashing boot 52)

**State:** boot 52 (0475) is written to BOOT p10 and read back (`db239b9c…`); the phone was left
rebooting/off ADB after the flash, with `tools/a3xelte-usblog.sh boot52` waiting for its CDC-ECM
interface. No boot 52 log exists yet. Only BOOT p10 was written; USERDATA p23, SYSTEM p20,
RECOVERY p11 and EFS p3 were untouched. Repo HEAD `634b4c3` (then the handoff commit).

**Boot 51 finding (on hardware, from the on-phone `.ips`):** both `backboardd` (CoreAnimation
`mtl_dealloc` queue) and `SpringBoard` (main run loop) died with SIGABRT after an uncaught
`NSInternalInconsistencyException: storage quarantined after failed GPU work`. The GPU had returned
status 5 for a 4-draw pass while its fragment job was still finishing (`job-still-active`,
`js_status=0x51`); the queue was poisoned for the boot and the plugin quarantined the surface.
The trigger is the 10 ms job-slot idle wait (fragment jobs reach 62.7 ms).

**Boot 52 contains (code written, not yet observed):** 0475 = 100 ms idle wait + accept a late
job whose header is complete; `set 383` runs a full-channel scan and logs its 4-KiB plist once;
DHCP trace cap 64; `a3spotcap=10` Spotlight cap; `net_trace=64`. The plugin's non-fatal
quarantine change is in `dev` (ios-userland run 49027806253 green) but **not** in boot 52's
payload.

**Next, in order:**
1. Reboot into boot 52 and capture (`sh tools/a3xelte-usblog.sh boot52`). Check: no
   `uncertain job (status 5)` and no `CRASH SpringBoard/backboardd`; `A5XELTE FB: swaps=…`
   rate with Spotlight capped; `scan request 383: … plist:` text; `net: DHCP in` or
   `net_trace` RX lines. Owner report needed: does Settings list networks and does Wi-Fi get a
   192.168.0.x address?
2. If the SIGABRT returns, build payload 0476 from the ios-userland artifact of run
   49027806253 (the plugin change in `A5MaliResourceDependencies.m`), apply it over 0468, run
   xnu.yml and flash. The payload inputs are in `out/payload-inputs` (git-ignored).
3. Wi-Fi if DHCP still has no reply: the `net_trace` RX list says whether the router answers at
   all, whether frames are VLAN-tagged (0x8100), or only unicast arrives (then the GTK/broadcast
   path is suspect; the GTK unwrap is in `w_eapol`/`w_aes_unwrap`). 383's plist text identifies
   the scan keys; if Settings still does not list networks, implement get 387 and the results
   path next.
4. FPS: 0469 did not lift the settled 9.3-10 fps (timer coalescing was already off in boot 51).
   The 24 fps window there was CPU presentation after the GPU queue died, not a GPU result.
   Boot 52's Spotlight cap is the first lever; if still ~10 fps, measure the 65-90 ms present
   waits and the CA display-link rate (`IOMFBDisplayRefresh`) rather than the GPU copy (2.7 ms).

**Private artifacts (never in git):** `out/a4/userdata-boot51.img` (pulled read only, includes
the `.ips` crash reports) and `out/b52/`; the live boot logs under `hwlogs/` stay untracked as in
previous sessions.
