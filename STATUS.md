# STATUS

States: `not started` / `code written` / `works in QEMU` / `works on hardware`.
`works on hardware` requires a log in `hwlogs/` captured by the phone owner. No exceptions.
A passing self-test on synthetic data is **not** hardware evidence.

Current milestone: **M0 (Setup) complete** (2026-12-08). The project is now a fork of ios-a5xelte
(branch `a3xelte`, see `docs/a3xelte-port-plan.md`). A1 done on hardware, including hang → watchdog → TWRP. A2: XNU entry marker seen on hardware.
Upstream A5 claims are **not** evidence for this phone; only `hwlogs/` from our SM-A310F counts here.

| Area | State | Evidence |
|---|---|---|
| Repo layout, .gitignore (no Apple/Samsung binaries) | code written | repo tree (not committed yet) |
| Reference sources pinned (`tools/a3xelte-fetch-refs.sh`) | code written | commits listed in `docs/a3xelte-hardware.md` |
| `docs/a3xelte-hardware.md` from DTS/kernel source | code written | citations in file; board revision, EL, load address, UART voltage, WDT clock still UNKNOWN |
| Backup procedure (`docs/a3xelte-recovery.md`, `tools/a3xelte-backup-partitions.sh`) | code written; **full backup waived by owner** (2026-12-08: "no system installed") | only BOOT was read (`hwlogs/m0-boot-stock.sha256`) |
| EFS separate backup | **waived by owner** (2026-12-08) | none. EFS (IMEI/radio calibration) is unrecoverable if ever damaged. We still never write it. |
| Hardware info capture (`tools/a3xelte-collect-hwinfo.sh`, `tools/a3xelte-scrub-ids.py`) | works on hardware | `hwlogs/m0-hwinfo-20261208-172904/` (TWRP 3.2.3-0, BL A310FXXS5CTJ2) |
| S-Boot load addresses (kernel 0x40205000, ramdisk 0x42000000, DTB 0x48000000) | works on hardware (observed, not yet used by our code) | `hwlogs/m0-hwinfo-20261208-172904/sboot_log_excerpt.txt:221-300` |
| No-UART feedback: S-Boot log + RST_STAT readable via `/proc/last_kmsg` in TWRP | works on hardware (observed) | `hwlogs/m0-hwinfo-20261208-172904/last_kmsg.txt` |
| PIT dump / BOOT partition name | works on hardware | `hwlogs/m0-pit.txt`: `BOOT`, flash file `boot.img`, 65536 blocks (32 MiB). `heimdall flash --BOOT` is the right command. |
| BOOT unpacker (`tools/a3xelte-unpack-bootimg.py`) | works on hardware data | parsed the real BOOT dump (`hwlogs/m0-bootimg-report.md`) and the TWRP 3.7.0 image; synthetic self-test passes |
| Stock BOOT format documented (`docs/a3xelte-bootimg.md`) | works on hardware (format read from the phone's BOOT) | `hwlogs/m0-bootimg-report.md`, `hwlogs/m0-boot-stock.sha256` |
| UART jig wiring / voltage | not planned | owner has no jig (2026-12-08). Feedback goes through the screen, `/proc/last_kmsg` and `/proc/reset_reason` read in TWRP |
| Fork of orhunnx/ios-a5xelte (`a3xelte` branch, base `003f32f`) | code written | `git log`; port plan `docs/a3xelte-port-plan.md` |
| A1 probe on SM-A310F: EL1, 4 KiB MMU, marker, reboot to TWRP | **works on hardware** | `hwlogs/a1-probe-20261208-180437/probe_record.txt` (EL1, MMU result 4, both record copies checksum OK) and its `last_kmsg.txt:22937-23096` (S-Boot: our image started, then SW_RST with INFORM3 recovery, TWRP) |
| Watchdog `0x101C0000` resets a hang | **works on hardware** | `hwlogs/a1-hold-20261208-180836/`: S-Boot `WDT2_RST (0x800000)` four times (`last_kmsg.txt:22721` on); timeout ≈32.3 s from counter cross-check |
| Hang → TWRP automatically (redirect on watchdog reset) | **works on hardware** | `hwlogs/a1-hold-redirect-20261208-181241/last_kmsg.txt:24483-24984`: hold image hangs, `WDT2_RST`, INFORM3 = 0, our image redirects, `SW_RST` + "INFORM3 = 12345674 ... REBOOT_MODE to 4", TWRP after 85 s with no keys. The hung run's record survived (`probe_record.txt`, stage 8, both copies OK). Needed because a watchdog reset clears INFORM3 (`hwlogs/a1-hold-20261208-180836/last_kmsg.txt:22894`) |
| A2 loader + XNU entry marker, a3xelte RAM window + ADT, 720×1280 console (`docs/a3xelte-a2.md`) | works on hardware (XNU entry marker); screen: XNU panics | `hwlogs/a2-xnu-20261208-195006/xnu_record.txt`: loader status 5 (jumped to XNU at PA 0x81415488, RAM 0x80000000+256 MiB), display result 1 (console drawn, DSIM 720×1280), **`XNUELTE1` present** at 0x469FF100. `sboot_lines.txt`: WDT2_RST then SW_RST; TWRP 59 s after `adb reboot`, no keys. BOOT sha256 `5d925dd1…1c82`, kernel run 48128922655 (118 patches, sha256 `3490d486…238b`). Screen (owner report, 2026-12-08): XNU panic text, last line "handshake structure not initialized" (printed by `panic_spin_shmcon` after the panic report, so XNU reached VM init, fbcon and its panic path). Panic reason: not yet captured. |
| A3 4 cores, GICv2, timer, RAM-disk root, eMMC read | not started | – |
| A4 iOS 16.7.16 (iPhone 8 Plus) root on USERDATA p23, log ring on SYSTEM p20, launchd → SpringBoard | not started | – |
| A5 display bridge 720×1280, keys, IST3032C touch | not started | – |
| XNU CI build (GitHub Actions on owner's fork) | works on hardware (entry marker only) | Run 48128922655 (macos-15-intel): "all 118 patches applied" (0001–0117 + `xnu/a3xelte/0300`), `kernel.development.a5xelte` 16,513,256 bytes, sha256 `3490d486…238b`; binary contains the 720×1280 block addresses and stride 2880, none of the A5 ones. Ran to the `XNUELTE1` marker on hardware (A2 row). Earlier run 48121643713: 117 patches, A5 screen layout. |
| XNU console copy in RAM (`a3ram=`, patch `0301`) | works on hardware | `hwlogs/a2-xnu-ram-20261208-202217/xnu_record.txt`: 3087 bytes of XNU console text read back from TWRP `last_kmsg` (ring at 0x468c2000, ESS pointer 0x469c2c18). Kernel run 48136043742. |
| A2 XNU progress | works on hardware (kernel boots to the root-device wait) | `hwlogs/a2-xnu-compat-20261208-204622/xnu_record.txt`: kernel run 48141541416 (A53 firehose, 0 LSE), cmdline + `-noprogress`, ADT compatible lists A5 names. Console: platform expert registered, `cpu=0 came alive; SGI1 OK`, A5XELTE AMFI/Sandbox, HFS registered, mbinit, network interfaces, then `Waiting on ... IOMedia ... Apple_HFS` (no root given). No panic; watchdog reset to TWRP in 60 s. Earlier stops, each fixed: LSE in libfirehose (`hwlogs/a2-xnu-ram-*`), `pe_init.c:314` progress assert (`hwlogs/a2-xnu-a53fh-*`), no platform driver for `samsung,a3xelte` (`hwlogs/a2-xnu-noprogress-*`). |
| A3: 4 CPUs (PSCI CPU_ON, GICv2 SGI1) | works on hardware | `hwlogs/a3-cpus4-20261208-204808/xnu_record.txt`: `cpus=4`: cpu1-3 `PSCI CPU_ON rc=0`, `came alive; SGI1 OK`, `4/4 CPUs initialized, SGI1 verified`, `mcache: 4 CPU(s)`; then the root-device wait, no panic. Now the default cmdline. |
| A3: eMMC read (XNU `a5xelte_emmc`, read-only) | works on hardware | `hwlogs/a3-emmc-20261208-204945/xnu_record.txt`: `emmcprobe=1`: `host ctrl=10 status=8906`, `GPT SYSTEM first=507904 sectors=6144000 read-only`; TWRP sysfs agrees (p20 start 507904, size 6144000). No write path enabled (no `emmcwrite`/`a5log`). |
| A3: RAM-disk root mount (`rd=md0`, empty 8 MiB HFS+) | works on hardware | `hwlogs/a3-ramdisk-20261208-205509/xnu_record.txt`: `Added memory device md0`, `BSD root: md0`, `hfs: mounted A3XNU on device b(1, 0)`, then `/sbin/launchd` exec fails errno 2 (empty volume, expected). BOOT 25,210,896 bytes. |
| eMMC GPT resize (owner decision; PIT unchanged) | works on hardware | TWRP sysfs after reboot: SYSTEM 64 MiB @507904, CACHE 200 MiB @638976, HIDDEN 16 MiB @1048576, USERDATA 14,496 MiB @1081344; GPT sectors 0–33 sha256 `f728b994…a9d0` kept by S-Boot; CACHE reformatted ext4 and mounts. Full backup first: `backups/20261208-210456` (25 images, hashes verified; not in git). Normal boot path also fine: XNU `GPT USERDATA first=1081344 sectors=29687808 read-only` (`hwlogs/a3-emmc-resized-20261208-212302`). |
| TWRP keeps settings on CACHE, no `/data` (RECOVERY rebuilt, owner-approved) | works on hardware | Booted from RECOVERY (`bootmode=2`): `Settings storage is '/cache'`, `InfoManager loading from '/cache/TWRP/.twrps'`. RECOVERY readback sha256 `a54b3d4c…40d5`. `tools/a3xelte-twrp-settings-on-cache.py` reproduces it byte-for-byte. |
