# Backup and recovery: SM-A310F (a3xelte)

Read this whole file before the first flash. Steps marked **[PHONE]** are yours.
Everything else runs on the PC, from the repo root.

## 1. The rules this procedure enforces

1. Test images go to **BOOT** (p10). Since 2026-12-08 (owner decision, `dev/a3xelte-port-plan.md`), the iOS root may
   also go to **USERDATA** (p23) and the log ring to **SYSTEM** (p20), only in the milestone that needs them and announced first.
   We never write sboot/bootloader, PARAM, EFS, CPEFS, RADIO/modem, CP debug,
   PERSISTENT or RECOVERY. RECOVERY keeps TWRP as the way back.
2. Nothing gets flashed until §2 is complete **and** `SHA256SUMS` has been verified.
3. Heimdall: never use `--repartition`, `--pit`, `--skip-size-check` or `--tflash`.
   The only Heimdall flash command in this project has the form `heimdall flash --BOOT <file>`.
   SYSTEM/USERDATA writes (A4 onward) go through TWRP `dd` to the by-name path, with a printed size and hash check.
4. UART: keep the adapter's **TX wire disconnected** until you need to type to the phone.
   S-Boot has a serial console that can write partitions and PARAM. An RX-only connection can't reach it by accident.

## 2. Backup procedure (do once, before any flash)

> **Owner decision 2026-12-08:** the full backup (§2.5) and the EFS backup (§2.6) are **waived**, because no OS is installed.
> Only BOOT was read: `stock/boot-stock.img`, sha256 in `hwlogs/m0-boot-stock.sha256`. That's enough for R2/R3 below.
> The rule that we never write EFS, PARAM, RADIO etc. is unchanged, and it's now the only protection for them.

### 2.0 Prerequisites
- PC: `adb`, `heimdall` (tested syntax: Heimdall v2.2.2), `python3`, ~16 GB free disk.
- Phone: TWRP installed in RECOVERY; battery above 60 %.

### 2.1 Button combinations (SM-A310F has a physical Home key)
| Target | How |
|---|---|
| **TWRP (recovery)** | Power off. Hold **Vol Up + Home + Power**. Release when the Samsung logo appears. |
| **Download mode** | Power off. Hold **Vol Down + Home + Power** until the warning screen, then press **Vol Up**. |
| **Forced reboot (hung phone)** | Hold **Vol Down + Power** for ~10 s until the screen goes off. **Immediately** switch to one of the combos above. |
| Leave download mode without flashing | Vol Down + Power ~10 s. |

### 2.2 Record the device state **[PHONE]**
1. Boot download mode. Photograph the text in the top-left corner, or type it out:
   `PRODUCT NAME`, `CURRENT BINARY`, `SYSTEM STATUS`, `FRP LOCK`, `OEM LOCK`,
   `KG STATE`/`RMM STATE` (if shown), `SECURE DOWNLOAD`, `AP SWREV`.
   Save it as `hwlogs/m0-download-mode.txt`.
2. Leave download mode with Vol Down + Power. Boot TWRP.

### 2.3 Collect hardware info (read-only)
```sh
adb devices                       # must list the phone as "recovery"
tools/a3xelte-collect-hwinfo.sh           # writes hwlogs/m0-hwinfo-<timestamp>/
```
Identifiers (serial, IMEI, MACs) are redacted automatically. Still skim the folder before you push it anywhere public.

### 2.4 Partition table, read-only, from download mode
```sh
# [PHONE] boot download mode first (2.1), then:
heimdall detect
heimdall print-pit --stdout-errors > hwlogs/m0-pit.txt     # phone reboots afterwards
grep -B2 -A12 'Partition Name: BOOT' hwlogs/m0-pit.txt
```
This confirms the PIT name of the boot partition. Every Heimdall command below assumes it is `BOOT`.
**If the name differs, stop and tell me.**

### 2.5 Full partition backup (read-only)
```sh
# [PHONE] boot TWRP (2.1). Then:
tools/a3xelte-backup-partitions.sh                 # all partitions incl. USERDATA (~12 GB, slow)
# or, if you accept losing user data on a disaster:
tools/a3xelte-backup-partitions.sh --no-userdata
```
The script refuses to run unless `ro.product.device` is `a3xelte*` and the phone is in TWRP.
It reads every partition under `/dev/block/platform/13540000.dwmmc0/by-name/`, plus
`mmcblk0boot0/1` and the first 8 MiB of the disk. It checks every dump against a hash
computed **on the phone**. The output goes to `backups/<timestamp>/` (gitignored).

Then verify on the PC:
```sh
cd backups/<timestamp> && sha256sum -c SHA256SUMS && cd -
```
(If TWRP lacked sha256sum the file is `MD5SUMS`; use `md5sum -c MD5SUMS`.)

### 2.6 Separate EFS backup (IMEI/calibration: irreplaceable)
EFS ends up in three independent places:
1. `backups/<timestamp>/EFS.img` from 2.5 (raw image).
2. A TWRP-format backup **[PHONE]**: TWRP → *Backup* → *Select Storage: Micro SDcard* →
   tick **only EFS** → swipe. Then copy it off the card:
   ```sh
   adb pull /external_sd/TWRP/BACKUPS/ backups/<timestamp>/twrp-efs/
   ```
   (If `/external_sd` doesn't exist, `adb shell ls /` and look for the SD mount.)
3. Copy the whole `backups/<timestamp>/` folder to a **second physical disk**, e.g. a USB stick:
   ```sh
   cp -a backups/<timestamp> /run/media/$USER/<stick>/a3xelte-backup-<timestamp>
   (cd /run/media/$USER/<stick>/a3xelte-backup-<timestamp> && sha256sum -c SHA256SUMS)
   ```

### 2.7 Keep and document the stock BOOT
```sh
mkdir -p stock
cp backups/<timestamp>/BOOT.img stock/boot-stock.img
sha256sum stock/boot-stock.img | tee hwlogs/m0-boot-stock.sha256
tools/a3xelte-unpack-bootimg.py stock/boot-stock.img -o stock/boot-stock_unpacked
cp stock/boot-stock_unpacked/report.md hwlogs/m0-bootimg-report.md
```
Paste me `hwlogs/m0-bootimg-report.md`. It turns the unknowns in `dev/a3xelte-bootimg.md` into facts.

Optional third source: the full stock firmware for your exact build (the `ro.bootloader` value, e.g. `A310FXXU…`).
Get it from Samsung's servers with a tool like `samloader`. Keep it in `firmware/` (gitignored).

**Checklist before any flash. Every box must be ticked:**
- [ ] `hwlogs/m0-download-mode.txt` written
- [ ] `hwlogs/m0-pit.txt` contains `Partition Name: BOOT`
- [ ] `sha256sum -c` on `backups/<ts>/` passes, on the PC **and** on the second disk
- [ ] TWRP EFS backup copied off the phone
- [ ] `stock/boot-stock.img` exists and its unpack report is in `hwlogs/`
- [ ] You have entered TWRP and download mode once each with the key combos (practice run)

## 3. Recovery ladder (try in order)

Every test image we build has a watchdog (rule 5). If the screen stays black or frozen,
**wait 60 s** first. The watchdog should reboot the phone by itself. Write down whether it did and how long it took.
That's evidence for dev/STATUS.md.

### R1: forced reboot
Hold **Vol Down + Power** ~10 s. As soon as the screen goes black, switch to the combo for R2 or R3.

### R2: restore stock BOOT with Heimdall (primary)
```sh
# [PHONE] download mode (Vol Down + Home + Power, then Vol Up)
heimdall detect
sha256sum -c hwlogs/m0-boot-stock.sha256          # file must be intact
heimdall flash --BOOT stock/boot-stock.img --stdout-errors
```
The phone reboots into the original system.
If Heimdall prints a session-end error **after** reaching 100 %, the flash is usually complete. Force-reboot (R1) and check that the phone boots.
If it fails **before** 100 %, don't panic: download mode is part of S-Boot, which we never touch, so you can always retry.
Re-plug the cable, re-enter download mode, run the same command again.

### R3: restore stock BOOT from TWRP (alternative, no download mode needed)
```sh
# [PHONE] TWRP (Vol Up + Home + Power)
adb push stock/boot-stock.img /tmp/boot-stock.img
adb shell sha256sum /tmp/boot-stock.img           # must equal hwlogs/m0-boot-stock.sha256
adb shell dd if=/tmp/boot-stock.img of=/dev/block/platform/13540000.dwmmc0/by-name/BOOT bs=1048576
adb shell sync
adb reboot
```
Type the `of=` path exactly. In this procedure it must end in `/BOOT`.

### R4: Odin (Windows), if Heimdall misbehaves
```sh
# on Linux, build an Odin package containing only boot.img:
mkdir -p out/odin && cp stock/boot-stock.img out/odin/boot.img
tar -H ustar -C out/odin -cf out/odin/boot-stock.tar boot.img
md5sum -t out/odin/boot-stock.tar >> out/odin/boot-stock.tar
mv out/odin/boot-stock.tar out/odin/boot-stock.tar.md5
```
In Odin: put `boot-stock.tar.md5` in the **AP** slot **only**. Leave BL, CP, CSC and PIT empty. Don't tick "Re-Partition". Press Start.

### What can't be fixed by these steps
Only damage to S-Boot, PARAM, EFS or RADIO. We never write any of them. If something ever *looks* like it did,
**stop and don't flash anything else.** Send me the download-mode screen text.

## 4. Flashing a test image (template used from M1 on)
```sh
# 1. the image must pass its own checks first (size, magic, trailer):
tools/a3xelte-unpack-bootimg.py out/<image>.img -o out/<image>_check | tail -3
# 2. [PHONE] download mode, then:
heimdall flash --BOOT out/<image>.img --stdout-errors
# 3. capture UART output into hwlogs/ (see §5) while it boots
# 4. go back to stock with R2 when done
```

## 5. UART jig: wiring and voltage check

> **Not used for now:** the owner has no jig (2026-12-08). This section only matters if one is bought later.

Micro-USB pinout (looking into the phone socket): 1 VBUS, 2 D−, 3 D+, 4 ID, 5 GND.
A UART jig puts a resistor between ID and GND, and the MUIC (SM5504) then switches D+/D− to the AP UART:
- **619 kΩ** = "Jig UART On", **523 kΩ** = "Jig UART Off" (both in the stock DT,
  `dev/a3xelte-hardware.md` §5). Either should route UART. 619 kΩ usually also powers the phone on.
- **Don't** connect the adapter's VCC to VBUS.
- Line settings: **115200 8N1** (`console=ttySAC1,115200n8` in the stock DT).

**Voltage check (mandatory, before the adapter's TX is ever connected):**
1. Plug the jig/breakout into the phone, with nothing else connected. Power the phone on.
2. With a multimeter, measure DC volts between GND (pin 5) and D+ (pin 3), then between GND and D− (pin 2).
3. The phone's TX line idles **high**. That reading is the I/O voltage: about 1.8 V, or about 2.8–3.3 V.
   Save the numbers in `hwlogs/m0-uart-voltage.txt`.
4. Set the adapter's I/O voltage to match, or use a level shifter. **Never put 3.3 V on a 1.8 V line.**

**Which pin is phone-TX: UNKNOWN, find it safely:**
connect **only adapter RX + GND**, first to D+ and then to D−. Run:
```sh
picocom -b 115200 --imap lfcrlf /dev/ttyUSB0 | tee hwlogs/m0-uart-sboot-$(date +%Y%m%d-%H%M%S).log
```
Then force-reboot the phone. The line that shows S-Boot text is phone-TX. Adapter RX is an input,
so this can't harm either side. If neither line shows anything, see a3xelte-hardware.md §5:
S-Boot may not log over the jig, and M1 will tell us more.

## R4. Undo the GPT edit (2026-12-08)

The primary GPT (eMMC sectors 0–33) was rewritten to resize SYSTEM/CACHE/HIDDEN/USERDATA; the signed PIT
(sectors 34–49) was not changed. Original 34 sectors: `backups/20261208-210456/gpt-old-34sectors.bin`
(sha256 `8263c571…72ea`; also the first 17,408 bytes of `disk_head_8M.img`). In TWRP, with nothing from
p20–p23 mounted:
```sh
adb push backups/20261208-210456/gpt-old-34sectors.bin /tmp/gpt-old.bin
adb shell 'umount /cache /data /sdcard 2>/dev/null; dd if=/tmp/gpt-old.bin of=/dev/block/mmcblk0 bs=512 count=34 && sync'
adb reboot recovery
```
Then restore HIDDEN/CACHE from the backup images if wanted (`dd` to the by-name path). If S-Boot ever refused to
boot because of the GPT, upload the **unmodified** signed PIT from download mode:
`heimdall flash --repartition --pit backups/20261208-210456/device.pit --BOOT backups/20261208-210456/BOOT.img` (untested).

## TWRP build in RECOVERY (since 2026-12-08)

RECOVERY holds `twrp-3.2.3-0-a3xelte-adbfix` rebuilt by `tools/a3xelte-twrp-settings-on-cache.py`
(owner-approved RECOVERY write): settings on `/cache` (`/cache/TWRP/.twrps`), no `/data` entry, so TWRP
never mounts, formats or factory-resets USERDATA (the iOS root). sha256 `a54b3d4c…40d5`, 29,134,864 bytes;
a copy is in the owner's Downloads folder. The original image (sha256 `d7423105…a68b`) is in Downloads and in
`backups/20261208-210456/RECOVERY.img`. To go back: from download mode
`heimdall flash --RECOVERY <original twrp .img>`.

### a3x2 candidate: Material 3 theme (2026-12-09, not yet written)

`tools/a3xelte-twrp-m3.py <original twrp .img> <out.img>` builds `3.2.3-0-a3x2` from the original image:
the a3x1 fstab change plus a Material 3 theme in `/twres` only (binary and kernel unchanged). 8 accent
colours (tonal palettes from a seed hue), dark or pure-black background, rounded controls, Settings >
Screen > Theme and Advanced > About. TWRP parses colours before it reads `.twrps`, so the choice is kept as
`/cache/TWRP/m3_accent.xml` / `m3_bg.xml`; the main page copies them to `/twres` and reloads once on start.
If the theme ever fails to load, adb still works in TWRP; flash the a3x1 or original image from download mode.

