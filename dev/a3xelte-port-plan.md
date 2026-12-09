# a3xelte (SM-A310F) port plan, based on ios-a5xelte

Decision 2026-12-08: this repository is a fork of
[orhunnx/ios-a5xelte](https://github.com/orhunnx/ios-a5xelte) (branch `main`, base commit
`003f32f`), the Galaxy A5 (2016) port. That port's README reports XNU 8796 + iOS 16 to the home
screen on a physical SM-A510F, with touch and keys (README, 2026-10-21). Its evidence log is
`dev/donor/A5XELTE_PROGRESS.md` and `dev/donor/a5xelte-bringup.md`. Our work lives on branch `main` (the only branch).
The A5 files stay untouched as the reference. New files use the `a3xelte` prefix.

Other forks checked 2026-12-08: `deiseil/ios-a5xelte` is upstream plus one CI tweak.
`Xsoleils/ios-a5xelte` `main` is still the donor baseline `11da58b`; its active work is the
Galaxy S7 `herolte` branches. Upstream orhunnx is the live a5xelte line.

## Owner decisions (2026-12-08)

| Topic | Decision |
|---|---|
| iOS version | iOS 16.7.16 (20H392, XNU 8796), as the A5 port. iOS 12.5.7 / n56ap is the fallback. |
| IPSW | **iPhone 8 Plus**, `iPhone_5.5_P3_16.7.16_20H392_Restore.ipsw` (`D211AP`), the exact file the A5 port reached the home screen with. Changed 2026-12-08 from iPhone 8: upstream staging, ADT identity and userland fixes are keyed to it, and 1080×1920 scales to 720×1280 at exactly 2/3. Its memory limits assume 3 GB; ours is 1.5 GB (jetsam tuning in A4). iPhone 8 (`iPhone_4.7_P3`) stays the fallback. |
| iOS root | **Internal eMMC**, like the A5: iOS root on USERDATA p23, log ring on SYSTEM p20. This replaces the original microSD rule. |
| XNU build | GitHub Actions macOS runner (`.github/workflows/xnu.yml`) on the owner's GitHub fork. |
| UART | None (no jig). Feedback goes through the screen and `/proc/last_kmsg` in TWRP. |
| Backups | Full and EFS backup waived (no OS installed). Only BOOT was read (`stock/boot-stock.img`). |
| Repartition | **Done 2026-12-08 (owner decision), GPT only.** The PIT is signed (about 4.6 KB of signature after its 27 entries; S-Boot logs `pit_check_signature (PIT) valid`), and download mode refused an edited PIT (`heimdall --repartition`: "Failed to receive PIT file part response"; nothing changed, verified). Instead the primary GPT (sectors 0–33; Samsung writes no backup GPT) was rewritten in TWRP: SYSTEM 64 MiB @507904, CACHE 200 MiB @638976 (reformatted ext4), HIDDEN 16 MiB @1048576, **USERDATA 14,496 MiB @1081344** (same end). 20 bytes changed. PIT and partitions 1–19 unchanged. S-Boot boots TWRP with it and keeps it. Way back: `dev/a3xelte-recovery.md` R4. |

## iOS root size vs USERDATA (measured 2026-12-08)

USERDATA p23 was 11,376 MiB (TWRP sysfs); since the GPT edit it is 14,496 MiB (full root fits, about 3 GiB free). IPSW roots measured through apfs-fuse, rounded to 4 KiB blocks,
hard links counted once: OS `087-86694-044.dmg` 8,001 MiB (317,822 entries), SystemOS 3,206 MiB, AppOS 9 MiB.
Full root about 11.2 GiB before HFS+ metadata: **does not fit**. With the A5's trim
(`tools/a5xelte-stage-ios-root.sh`: only six UI apps, no LinguisticData, PreinstalledAssetsV2, Health,
NanoTimeKit, Assistant, OnBoardingBundles, Audio) OS is 5,572 MiB, total about 8.8 GiB: fits with about 2 GiB free.
SYSTEM+CACHE+HIDDEN+USERDATA are contiguous (14,776 MiB); merging them needs a PIT change: not done.

## Safety rules for this branch

1. Writable partitions: **BOOT p10** (any test image). **SYSTEM p20** and **USERDATA p23** only in the
   milestone that needs them, each write announced first. Never: RECOVERY p11 (TWRP), EFS p3, CPEFS,
   PARAM p9, RADIO, CDMA-RADIO, m9kefs1-3, PERSISTENT, PERSDATA, BOTA0/1, sboot/eMMC boot areas, the GPT.
   Partition numbers are verified from our phone: `hwlogs/m0-hwinfo-20261208-172904/by_name.txt`.
2. ~~No PMIC regulator writes and no clock raises~~: **lifted by the owner 2026-12-08** ("ignore rule 4").
   The A5's touch-power (`0119`–`0123`, LDO33), GPU-power (`0129` BUCK4), clock (`0130`, `0227`) and
   later PLL/MIF work may be ported. Working practice: regulator voltages and clock rates come from this
   phone's own Samsung DT / kernel tables (cited), never from guesses or from the A5 alone.
3. Every BOOT image arms the watchdog at **our** address (see the table below), and failures reboot to TWRP.
4. Recovery: TWRP is always reachable (Vol Up + Home + Power). BOOT is restored with
   `heimdall flash --BOOT stock/boot-stock.img` (`dev/a3xelte-recovery.md` R2).
5. Evidence rules from dev/STATUS.md apply: "works on hardware" needs a log in `hwlogs/`.

## What differs from the A5 (verified on our phone, not assumed)

| Item | A5 (SM-A510F) in upstream | a3xelte (SM-A310F) | Where it's hardcoded upstream | Evidence for our value |
|---|---|---|---|---|
| CPU clusters | 8 cores, 2 clusters; 4 tested | 4 cores, cluster 0 only (`exynos7580-q.dtsi`) | XNU SMP patches (`0112`+) | `dev/a3xelte-hardware.md` §1 |
| **Watchdog** | `0x101B0000` | **`0x101C0000`**, PMU reset bit 23 (`CPU_WDTRESET`) | `shim/a5xelte/watchdog.h:18`, `shim/a5xelte/xnu_boot.c:142-149` | quad DTSI `:729-737`; TWRP iomem lists `101c0000` (`hwlogs/.../proc_iomem.txt`) |
| **RAM** | 2 GB, XNU window `0x80000000–0xA0000000` (opt. `0xAE000000`) | 1527 MiB `0x40000000–0x9F6FFFFF`. **Modem `0x90000000`+92 MiB, ION/MFC `0x99000000`+, EL3 `0x9F700000`** sit inside the A5 window | `shim/a5xelte/xnu_boot.c:11-21`, `tools/mkadt_a5xelte.py`, `tools/a5xelte-pack-metal-boot.py`, `tools/test-a5xelte-ram-window.py` | `hwlogs/.../sboot_log_excerpt.txt:279-282`; reserve-1500MB DTSI |
| XNU window candidate | – | `0x68000000–0x90000000` (640 MiB): above framebuffer `0x67000000`+3.5 MiB, below the modem. **Crosses the 1 GiB boundary at `0x80000000`**; check the loader's `mmu4k.c` tables first. Fallback `0x68000000–0x80000000` (384 MiB). | – | to verify |
| Panel | 1080×1920, stride 4320 | **720×1280, stride 2880**, S6E3AA2, command mode + HW trigger | `tools/mkadt_a5xelte.py`, patches `0082`, `0089`, `0109`, `0154`, `0170` | `hwlogs/.../display_sysfs.txt`, `sboot_log_excerpt.txt:199` |
| Framebuffer | `0x67000000` | `0x67000000` (same) | – | `hwlogs/.../proc_cmdline.txt` |
| Touch | Zinitix ZT7538, PMIC LDO33 power | **Imagis IST3032C**, I2C `0x50` on `i2c@13850000`, IRQ `gpa1-1`, rail `tsp_avdd` | patches `0118`–`0123`, `0207` | DTS `:419-437` |
| Keys | Home `gpa2-5`, power/volume | Home `gpa2-5`, power `gpa2-7`, vol `gpa2-0/1` (to compare) | `0118` | DTS `:166-194` |
| DTBH board revision | `SBOOT_HW_REV = 4` | **2** (entry hw_rev 2–7) | `tools/a5xelte-pack-probe.py:20` | `sboot_log_excerpt.txt:256` |
| Stock DTB | A5's | ours, from `stock/boot-stock.img` (never committed) | packers' reference BOOT argument | `hwlogs/m0-bootimg-report.md` |
| Entry / load | EL1, Image `0x40205000`, FDT `0x48000000`, ramdisk `0x42000000` | same addresses observed; **EL1 confirmed** (`hwlogs/a1-probe-20261208-180437/probe_record.txt`) | – | `sboot_log_excerpt.txt:221,256,298-300` |
| Log page | `0x469FF000` (last page of ESS `log_kernel`) | same region exists (`log_kernel` `0x46800000`+2 MiB) | `shim/a5xelte/*.S`, `xnu_boot.c:10` | `hwlogs/.../dmesg.txt:90` |
| eMMC | DW-MMC `0x13540000`, GPT SYSTEM p20 / USERDATA p23 | same controller; p20 = 3000 MiB, p23 = 11376 MiB | patches `0104`, `0108`, `0110` | `hwlogs/.../proc_partitions.txt` |
| Userland | iPhone 8 Plus 16.7.16 (`d211ap`) | same IPSW; display bridge scales 1080×1920 to 720×1280 | `tools/mkadt_a5xelte.py`, userland tweaks | owner decision 2026-12-08 |
| RAM pressure | 2 GB | 1.5 GB, so jetsam limits need care | – | – |

## Milestones (replace the original M1–M5)

| # | Goal | Built from upstream | Writes |
|---|---|---|---|
| **A1** | `probe4k` on our phone: EL, 4 KiB MMU, CNTFRQ, marker in `last_kmsg`, auto-reboot to TWRP. Watchdog moved to `0x101C0000`. | `shim/a5xelte/probe4k.S`, `build-probe4k.sh`, `tools/a5xelte-pack-probe.py` | BOOT |
| **A2** | Loader + XNU entry marker (`XNUELTE1`) with our RAM window and an a3xelte ADT. First XNU text on the 720×1280 screen. | `build-xnu-boot.sh`, `mkadt_a5xelte.py` → `mkadt_a3xelte.py`, CI `xnu.yml` | BOOT |
| **A3** | 4 cores, GICv2 SGI, timer, RAM-disk root mount, eMMC read. | patches `0082`–`0112` | BOOT |
| **A4** | iOS 16.7.16 (iPhone 8 Plus) root on USERDATA, log ring on SYSTEM, launchd → SpringBoard. | `0104`–`0110`, root staging tools | BOOT, SYSTEM, USERDATA |
| **A5** | Display bridge at 720×1280, keys, IST3032C touch (PMIC question first). | `0109`, `0118`–`0123` | BOOT |
| later | GPU (Mali-T720 work upstream), battery, Wi-Fi | upstream GPU series | – |

## Prerequisites on the PC (owner)

```sh
sudo pacman -S --needed aarch64-linux-gnu-gcc dtc github-cli
gh auth login
```
Then fork `orhunnx/ios-a5xelte` on GitHub (public repos get free macOS minutes) and tell me the fork name.
Pushing branch `a3xelte` there is an outward-facing step. I'll ask before doing it.
