# STATUS

States: `not started` / `code written` / `works in QEMU` / `works on hardware`.
`works on hardware` requires a log in `hwlogs/` captured by the phone owner. No exceptions.
A passing self-test on synthetic data is **not** hardware evidence.

Current milestone: **M0 (Setup) complete** (2026-12-08). The project is now a fork of ios-a5xelte
(branch `a3xelte`, see `docs/a3xelte-port-plan.md`). A1 done on hardware, including hang → watchdog → TWRP. Next: **A2** (loader + XNU entry marker).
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
| A2 loader + XNU entry marker, a3xelte RAM window + ADT, 720×1280 console (`docs/a3xelte-a2.md`) | code written | Loader builds (`shim/a3xelte/build-xnu-boot.sh`); ADT and BOOT pack offline-checked with the run-48121643713 kernel. Not run on hardware. |
| A3 4 cores, GICv2, timer, RAM-disk root, eMMC read | not started | – |
| A4 iOS 16.7.16 (iPhone 8 Plus) root on USERDATA p23, log ring on SYSTEM p20, launchd → SpringBoard | not started | – |
| A5 display bridge 720×1280, keys, IST3032C touch | not started | – |
| XNU CI build (GitHub Actions on owner's fork) | code written (builds) | Run 48121643713 (macos-15-intel): "all 117 patches applied" (`xnu/a3xelte-series.txt`), `kernel.development.a5xelte` arm64 Mach-O 16,513,256 bytes, sha256 `7d2a95fe…8124405`, xnu-8796.141.3. Still the A5 configuration: not adapted to the SM-A310F, not run on hardware. |
