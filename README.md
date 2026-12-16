# iOS on the Galaxy A3 (2016)

iOS 16.7.16 running on a Samsung Galaxy A3 2016 (SM-A310F). Experimental.

![demo](media/demo.gif)

**Works:** lock and home screen, touch, all four buttons, stock apps, Wi-Fi (WPA2 and open),
SSH over Wi-Fi, screen off with the power key and after the Auto-Lock time.
**Not yet:** brightness, Metal/GPU rendering (the CPU draws, the GPU only copies frames), cellular,
sound, camera, Bluetooth. It is slow (about 6-12 frames a second).

> This replaces Android on the phone. You need TWRP and a full backup. Only use a phone you can afford to lose.

## You need

- SM-A310F with TWRP installed (Vol Up + Home + Power to enter it)
- A Linux PC with `adb`, `python3`, `rsync`, `apfs-fuse`, `hfsprogs`, an AArch64 cross compiler
- The iPhone 8 Plus iOS 16.7.16 IPSW (from Apple)
- For Wi-Fi: `bcmdhd_sta.bin` and `nvram_net.txt` for the a3xelte from the LineageOS vendor
  tree (`proprietary_vendor_samsung`, `a3xelte/proprietary/vendor/etc/wifi/`)

## Install

1. **Back up the phone** (in TWRP, from the PC):
   ```sh
   tools/a3xelte-backup-partitions.sh
   ```
2. **Get the kernel:** download `xnu-kernel` from the latest successful
   [xnu workflow run](../../actions/workflows/xnu.yml) and unzip it.
3. **Wi-Fi files** (optional): put the two firmware files in `out/wifi-fw/`. To join a network at
   boot, add `out/wifi-fw/a3wifi.conf` with `ssid=NAME` and `psk=PASSWORD` lines. These files end
   up inside the boot image: never share or commit it.
4. **Build the boot image:**
   ```sh
   A4=1 A2_CMDLINE="debug=0xc serial=3 cpus=4 keepsyms=1 -noprogress rd=emmcroot0 emmcroot=USERDATA emmcwrite=1 cs_enforcement_disable=1 unentitled_ios_sim_launch=1 ignition_level=1 wdt_test=no_user_checkin launchd_unsecure_cache=1 wdt=-1 a5fb_noconsole=1 a3touchpwr=3 a5gpu=8 a5fb_perf=1 a3wifi=1 a3apps=1 a3wifi_fifo32=1 a3top=0 a3widgetcap=5 a3fb_cahz=60" \
     tools/a3xelte-build-a2.sh kernel.development.a5xelte out/
   ```
5. **Build the iOS root image** (unzip the IPSW; the three `.dmg` files are the OS, SystemOS and AppOS images).
   For SSH, first download the `a3xelte-sshd` artifact from the
   [sshd workflow](../../actions/workflows/sshd.yml) and set the two variables; leave them out otherwise:
   ```sh
   sudo tools/mkiosroot.sh OS.dmg SYSTEMOS.dmg APPOS.dmg out/ios-root.img 15200157696
   sudo A3_SSHD_STAGE=path/to/a3xelte-sshd A3_SSHD_PUBKEY=$HOME/.ssh/id_ed25519.pub \
     tools/a3xelte-a4-root.sh out/ios-root.img
   ```
6. **Flash** (phone in TWRP):
   ```sh
   tools/a3xelte-flash-userdata-twrp.sh out/ios-root.img   # ~15 GB, resumable
   tools/a3xelte-flash-boot-twrp.sh out/boot-a2-xnu.img
   ```
7. **Reboot.** The first boot sits on the Apple logo for about 20 minutes. Don't interrupt it.

SSH (if installed): `ssh root@<phone-ip>`, a few minutes after the home screen appears.

## Go back to Android

In TWRP, flash the stock boot image from your backup, then wipe Data in TWRP:
```sh
tools/a3xelte-flash-boot-twrp.sh backups/<date>/BOOT.img
```

## Credits

- Based on [ios-a5xelte](https://github.com/orhunnx/ios-a5xelte) (Galaxy A5 2016) and ios-sweet (Redmi Note 10 Pro)
- License: MIT ([LICENSE](LICENSE)), XNU changes APSL-2.0 ([LICENSES/](LICENSES/)). No Apple or Samsung firmware is included.
