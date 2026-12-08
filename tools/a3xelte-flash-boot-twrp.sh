#!/bin/sh
# a3xelte-flash-boot-twrp.sh IMAGE - write IMAGE to BOOT (p10) through TWRP adb.
# The only partition this script can write is BOOT. It refuses unless:
#   * adb is in recovery state (TWRP),
#   * by-name/BOOT resolves to mmcblk0p10 and is exactly 32 MiB,
#   * IMAGE starts with ANDROID! and fits in 32 MiB,
#   * the pushed copy hashes the same on the phone.
# After dd it reads the written bytes back and compares hashes. It does not reboot.
# Restore stock: run it with stock/boot-stock.img (docs/a3xelte-recovery.md R3).
set -eu
img=${1:?usage: $0 IMAGE}
BOOT=/dev/block/platform/13540000.dwmmc0/by-name/BOOT
die() { echo "REFUSED: $*" >&2; exit 1; }

[ "$(adb get-state 2>/dev/null)" = recovery ] || die "phone is not in TWRP (adb get-state != recovery)"
[ "$(head -c 8 "$img")" = "ANDROID!" ] || die "$img is not an Android boot image"
size=$(stat -c %s "$img")
[ "$size" -le 33554432 ] || die "$img is larger than 32 MiB"
target=$(adb shell readlink -f $BOOT | tr -d '\r')
[ "$target" = /dev/block/mmcblk0p10 ] || die "BOOT resolves to '$target', expected /dev/block/mmcblk0p10"
psize=$(adb shell blockdev --getsize64 "$target" | tr -d '\r')
[ "$psize" = 33554432 ] || die "BOOT size is $psize, expected 33554432"

local_sha=$(sha256sum "$img" | cut -d' ' -f1)
echo "image  $img  $size bytes  sha256 $local_sha"
adb push "$img" /tmp/a3x-boot.img >/dev/null
remote_sha=$(adb shell sha256sum /tmp/a3x-boot.img | cut -d' ' -f1 | tr -d '\r')
[ "$remote_sha" = "$local_sha" ] || die "pushed copy hash differs ($remote_sha)"

echo "writing BOOT ($target) ..."
adb shell "dd if=/tmp/a3x-boot.img of=$target bs=1048576 && sync"
back_sha=$(adb shell "head -c $size $target | sha256sum" | cut -d' ' -f1 | tr -d '\r')
adb shell rm -f /tmp/a3x-boot.img
[ "$back_sha" = "$local_sha" ] || { echo "READBACK MISMATCH: $back_sha - do not reboot; rewrite or restore stock" >&2; exit 2; }
echo "BOOT written and read back: sha256 $back_sha (first $size bytes)"
