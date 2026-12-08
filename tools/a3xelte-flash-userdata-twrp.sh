#!/bin/bash
# a3xelte-flash-userdata-twrp.sh IMAGE - write the iOS root HFS+ image to USERDATA (p23)
# from TWRP in 256 MiB chunks, each verified by sha256 on the phone. Milestone A4+,
# owner-approved partition. Never reboots. Writes nothing else.
#
# Resumable: chunks whose on-phone hash already matches are skipped, so a rerun after
# a USB drop (seen 2026-12-08: VBUS lost 9 min into a single 15 GB stream) only
# rewrites what is missing. A failed chunk is retried after waiting for adb. All-zero
# chunks are written by the phone from /dev/zero instead of crossing USB.
#
# The image must be exactly the size of USERDATA (GPT since 2026-12-08: 29,687,808
# sectors = 15,200,157,696 bytes), a multiple of 4 MiB, and start with an HFS+/HFSX
# volume header. Streaming uses `adb shell -T` (binary-exact on this TWRP; `adb exec-in`
# is not).
set -euo pipefail
img=${1:?usage: $0 IMAGE}
part=/dev/block/platform/13540000.dwmmc0/by-name/USERDATA
BS=4194304 PER=64   # 64 x 4 MiB = 256 MiB per chunk
ash() { adb shell "$@" 2>/dev/null | tr -d '\r'; }
check_phone() {
    [ "$(adb get-state 2>/dev/null)" = recovery ] || { echo "phone is not in TWRP" >&2; return 1; }
    [ "$(ash "readlink -f $part")" = /dev/block/mmcblk0p23 ] || { echo "USERDATA is not mmcblk0p23" >&2; return 1; }
    if ash "grep -q '^/dev/block/mmcblk0p23 ' /proc/mounts && echo mounted" | grep -q mounted; then
        echo "mmcblk0p23 is mounted in TWRP; unmount it first" >&2; return 1
    fi
}
check_phone
node=/dev/block/mmcblk0p23
psize=$(ash "blockdev --getsize64 $node")
isize=$(stat -c %s "$img")
[ "$psize" = "$isize" ] || { echo "size mismatch: partition $psize, image $isize" >&2; exit 1; }
(( isize % BS == 0 )) || { echo "image size is not a multiple of 4 MiB" >&2; exit 1; }
sig=$(dd if="$img" bs=1 skip=1024 count=2 2>/dev/null)
case "$sig" in H+|HX) ;; *) echo "image has no HFS+/HFSX header at 1024 ('$sig')" >&2; exit 1 ;; esac
blocks=$(( isize / BS )); chunks=$(( (blocks + PER - 1) / PER ))
start=$(date +%s); written=0
# START=N: begin at chunk N (chunks before it were verified by an earlier run of this script).
for (( i = ${START:-0}; i < chunks; i++ )); do
    skip=$(( i * PER )); count=$(( blocks - skip < PER ? blocks - skip : PER ))
    want=$(dd if="$img" bs=$BS skip=$skip count=$count 2>/dev/null | sha256sum | cut -d' ' -f1)
    for try in 1 2 3 4; do
        got=$(ash "dd if=$node bs=$BS skip=$skip count=$count 2>/dev/null | sha256sum" | cut -d' ' -f1) || got=
        [ "$got" = "$want" ] && break
        [ "$try" = 4 ] && { echo "chunk $i/$chunks: still differs after 3 writes" >&2; exit 1; }
        echo "chunk $i/$chunks: writing (try $try)"
        if [ "$want" = "$(dd if=/dev/zero bs=$BS count=$count 2>/dev/null | sha256sum | cut -d' ' -f1)" ]; then
            # all-zero chunk (free space): the phone writes it from /dev/zero, nothing over USB
            ash "dd if=/dev/zero of=$node bs=$BS seek=$skip count=$count 2>/dev/null; sync" >/dev/null
        else
            dd if="$img" bs=$BS skip=$skip count=$count 2>/dev/null |
                adb shell -T "dd of=$node bs=$BS seek=$skip 2>/dev/null; sync"
        fi || {
            echo "chunk $i: transfer failed; waiting for TWRP adb..." >&2
            adb wait-for-recovery; check_phone; }
        written=$(( written + 1 ))
    done
    echo "chunk $i/$chunks ok"
done
echo "USERDATA matches the image in all $chunks chunks ($written chunk writes, $(( $(date +%s) - start )) s)"
echo "image sha256 $(sha256sum "$img" | cut -d' ' -f1)"
