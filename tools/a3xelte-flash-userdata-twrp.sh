#!/bin/sh
# a3xelte-flash-userdata-twrp.sh IMAGE - write the iOS root HFS+ image to USERDATA (p23)
# from TWRP, then hash the whole partition on the phone and compare. Milestone A4+,
# owner-approved partition. Never reboots. Writes nothing else.
#
# The image must be exactly the size of USERDATA (GPT since 2026-12-08: 29,687,808
# sectors = 15,200,157,696 bytes) and start with an HFS+/HFSX volume header.
# Streaming uses `adb shell -T` (binary-exact on this TWRP; `adb exec-in` is not).
set -eu
img=${1:?usage: $0 IMAGE}
part=/dev/block/platform/13540000.dwmmc0/by-name/USERDATA
[ "$(adb get-state 2>/dev/null)" = recovery ] || { echo "phone is not in TWRP" >&2; exit 1; }
node=$(adb shell "readlink -f $part" | tr -d '\r')
[ "$node" = /dev/block/mmcblk0p23 ] || { echo "USERDATA resolves to '$node', expected mmcblk0p23" >&2; exit 1; }
psize=$(adb shell "blockdev --getsize64 $node" | tr -d '\r')
isize=$(stat -c %s "$img")
[ "$psize" = "$isize" ] || { echo "size mismatch: partition $psize, image $isize" >&2; exit 1; }
sig=$(dd if="$img" bs=1 skip=1024 count=2 2>/dev/null)
case "$sig" in H+|HX) ;; *) echo "image has no HFS+/HFSX header at 1024 ('$sig')" >&2; exit 1 ;; esac
if adb shell "grep -q '^$node ' /proc/mounts && echo mounted" | grep -q mounted; then
    echo "$node is mounted in TWRP; unmount it first" >&2; exit 1
fi
echo "hashing image on the PC..."
want=$(sha256sum "$img" | cut -d' ' -f1)
echo "writing $isize bytes to $node (USERDATA)..."
start=$(date +%s)
adb shell -T "dd of=$node bs=4194304 2>/dev/null; sync" < "$img"
echo "written in $(( $(date +%s) - start )) s; hashing USERDATA on the phone..."
got=$(adb shell "sha256sum $node" | tr -d '\r' | cut -d' ' -f1)
if [ "$got" = "$want" ]; then
    echo "USERDATA written and read back: sha256 $want ($isize bytes)"
else
    echo "READBACK MISMATCH: image $want, USERDATA $got" >&2
    exit 1
fi
