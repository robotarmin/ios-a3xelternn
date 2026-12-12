# iOS on the Galaxy A3 (2016)

iOS 16.7.16 running on a Samsung Galaxy A3 2016 (SM-A310F). Experimental.

![demo](media/demo.gif)

**Works:** boots to the lock and home screen, touch, all four buttons, GPU-accelerated drawing
(Mali-T720), Wi-Fi association (IP configuration still in progress).
**Not yet:** stable Wi-Fi/IP setup, cellular, sound, camera. It is slow.

> This replaces Android on the phone. You need TWRP and a full backup. Only use a phone you can afford to lose.

## You need

- SM-A310F with TWRP installed (Vol Up + Home + Power to enter it)
- A Linux PC with `adb`, `python3`, `rsync`, `apfs-fuse`, `hfsprogs`
- The iPhone 8 Plus iOS 16.7.16 IPSW (from Apple)

## Install

1. **Back up the phone** (in TWRP, from the PC):
   ```sh
   tools/a3xelte-backup-partitions.sh
   ```
2. **Make room for iOS:** USERDATA is 11.4 GB as shipped, too small for the iOS root. This grows it to
   14.5 GB by shrinking Android's SYSTEM and HIDDEN (only the GPT changes; the old one is saved in `backups/`):
   ```sh
   tools/a3xelte-resize-userdata.sh
   ```
3. **Get the kernel:** download `xnu-kernel` from the latest successful
   [xnu workflow run](../../actions/workflows/xnu.yml) and unzip it.
4. **Build the boot image:**
   ```sh
   A4=1 A2_CMDLINE="debug=0xc serial=3 cpus=4 keepsyms=1 -noprogress rd=emmcroot0 emmcroot=USERDATA emmcwrite=1 cs_enforcement_disable=1 launchd_unsecure_cache=1 wdt=-1 a5log=1 a5fb_keep_on=1 a5fb_noconsole=1" \
     tools/a3xelte-build-a2.sh kernel.development.a5xelte out/
   ```
5. **Build the iOS root image** (unzip the IPSW; the three `.dmg` files are the OS, SystemOS and AppOS images):
   ```sh
   sudo tools/mkiosroot.sh OS.dmg SYSTEMOS.dmg APPOS.dmg out/ios-root.img 15200157696
   sudo tools/a3xelte-a4-root.sh out/ios-root.img
   ```
6. **Flash** (phone in TWRP):
   ```sh
   tools/a3xelte-flash-userdata-twrp.sh out/ios-root.img   # ~15 GB, resumable
   tools/a3xelte-flash-boot-twrp.sh out/boot-a2-xnu.img
   ```
7. **Reboot.** The first boot sits on the Apple logo for about 20 minutes. Don't interrupt it.

## Go back to Android

In TWRP, put the original partition table back and flash the stock boot image from your backup:
```sh
adb push backups/gpt-before-resize-<time>.bin /tmp/gpt.bin
adb shell 'dd if=/tmp/gpt.bin of=/dev/block/mmcblk0 bs=512 count=34 && sync' && adb reboot recovery
tools/a3xelte-flash-boot-twrp.sh backups/<date>/BOOT.img
```
Then restore SYSTEM, HIDDEN and CACHE from the backup images and wipe Data in TWRP (or flash stock firmware with Odin).

## Credits

- Based on [ios-a5xelte](https://github.com/orhunnx/ios-a5xelte) (Galaxy A5 2016) and ios-sweet (Redmi Note 10 Pro)
- License: MIT ([LICENSE](LICENSE)), XNU changes APSL-2.0 ([LICENSES/](LICENSES/)). No Apple or Samsung firmware is included.
