#!/bin/bash
# a3xelte-pull-userdata.sh BASE.img OUT.img - copy of the phone's USERDATA (p23) from TWRP,
# fetching only what iOS changed. Read only on the phone.
#
# BASE is the root image last written with a3xelte-flash-userdata-twrp.sh. OUT starts as a
# copy of BASE; for every 256 MiB chunk the phone's sha256 is compared with BASE's, and only
# differing chunks are pulled (adb exec-out dd) and verified against the phone's hash.
# Mount the result read only on the PC (it holds iOS's /private/var: installed apps, logs,
# crash reports). OUT is private device data: keep it under out/ (ignored by git).
set -euo pipefail
base=${1:?usage: $0 BASE.img OUT.img}
out=${2:?usage: $0 BASE.img OUT.img}
node=/dev/block/mmcblk0p23
BS=4194304 PER=64   # 64 x 4 MiB = 256 MiB per chunk, as the flash script
[ "$(adb get-state 2>/dev/null)" = recovery ] || { echo "phone not in TWRP" >&2; exit 1; }
psize=$(adb shell "blockdev --getsize64 $node" | tr -d '\r')
bsize=$(stat -c %s "$base")
[ "$psize" = "$bsize" ] || { echo "size mismatch: phone $psize, base $bsize" >&2; exit 1; }
[ -e "$out" ] || cp --reflink=auto --sparse=always "$base" "$out"
blocks=$(( bsize / BS )); chunks=$(( (blocks + PER - 1) / PER )); pulled=0
for (( i = 0; i < chunks; i++ )); do
    skip=$(( i * PER )); count=$(( blocks - skip < PER ? blocks - skip : PER ))
    got=$(adb shell "dd if=$node bs=$BS skip=$skip count=$count 2>/dev/null | sha256sum" | cut -d' ' -f1)
    have=$(dd if="$out" bs=$BS skip=$skip count=$count 2>/dev/null | sha256sum | cut -d' ' -f1)
    [ "$got" = "$have" ] && continue
    for try in 1 2 3; do
        adb exec-out "dd if=$node bs=$BS skip=$skip count=$count 2>/dev/null" |
            dd of="$out" bs=$BS seek=$skip conv=notrunc iflag=fullblock 2>/dev/null
        have=$(dd if="$out" bs=$BS skip=$skip count=$count 2>/dev/null | sha256sum | cut -d' ' -f1)
        [ "$got" = "$have" ] && break
        [ "$try" = 3 ] && { echo "chunk $i: pulled data does not match the phone" >&2; exit 1; }
    done
    pulled=$(( pulled + 1 )); echo "chunk $i/$chunks pulled"
done
echo "$out matches USERDATA ($pulled of $chunks chunks pulled)"
