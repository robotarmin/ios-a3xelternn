#!/bin/bash
# a3xelte-resize-userdata.sh - grow USERDATA to 14,496 MiB so the full iOS root fits.
#
# Phone in TWRP. Rewrites only the primary GPT (eMMC sectors 0-33): SYSTEM 3000 -> 64 MiB,
# CACHE 200 MiB moved, HIDDEN -> 16 MiB, USERDATA starts at sector 1081344 and keeps its end.
# The signed PIT (sectors 34-49) and partitions 1-19 are not touched; Samsung writes no
# backup GPT on this phone. CACHE is reformatted (ext4). Android's SYSTEM and HIDDEN contents
# are lost: run tools/a3xelte-backup-partitions.sh first.
#
# The old 34 sectors are saved to backups/gpt-before-resize-<time>.bin. Undo: write them
# back with dd (dev/a3xelte-recovery.md R4). Running it again on a resized phone does nothing.
set -euo pipefail
cd "$(dirname "$0")/.."
DISK=/dev/block/mmcblk0
CACHE=/dev/block/platform/13540000.dwmmc0/by-name/CACHE
ash() { adb shell "$@" 2>/dev/null | tr -d '\r'; }

[ "$(adb get-state 2>/dev/null)" = recovery ] || { echo "phone is not in TWRP" >&2; exit 1; }
case "$(ash getprop ro.product.device)" in a3xelte*) ;; *) echo "not an SM-A310F (a3xelte)" >&2; exit 1 ;; esac
[ "$(ash cat /sys/block/mmcblk0/size)" = 30777344 ] || { echo "unexpected eMMC size" >&2; exit 1; }

mkdir -p backups
old=backups/gpt-before-resize-$(date +%Y%m%d-%H%M%S).bin
new=$(mktemp)
trap 'rm -f "$new"' EXIT
adb exec-out "dd if=$DISK bs=512 count=34 2>/dev/null" > "$old"
[ "$(stat -c %s "$old")" = 17408 ] || { echo "GPT read failed" >&2; exit 1; }

rc=0
python3 -I - "$old" "$new" <<'EOF' || rc=$?
import struct, sys, zlib
old = open(sys.argv[1], 'rb').read()
H, E = 512, 1024
assert old[H:H + 8] == b'EFI PART', 'no GPT header'
hs, = struct.unpack_from('<I', old, H + 12)
n, esize = struct.unpack_from('<II', old, H + 80)
lay = {'SYSTEM': (507904, 131072), 'CACHE': (638976, 409600), 'HIDDEN': (1048576, 32768),
       'USERDATA': (1081344, 30769151 - 1081344 + 1)}
new = bytearray(old); seen = set(); same = True
for i in range(n):
    o = E + i * esize
    name = old[o + 56:o + 128].decode('utf-16le').rstrip('\0')
    if name not in lay:
        continue
    fl, ll = struct.unpack_from('<QQ', old, o + 32)
    if name == 'USERDATA':
        assert ll == 30769151, f'USERDATA ends at {ll}, expected 30769151'
    s, c = lay[name]
    same &= (fl, ll) == (s, s + c - 1)
    struct.pack_into('<QQ', new, o + 32, s, s + c - 1)
    seen.add(name)
assert seen == set(lay), f'partitions missing: {set(lay) - seen}'
if same:
    print('already resized'); sys.exit(3)
struct.pack_into('<I', new, H + 88, zlib.crc32(bytes(new[E:E + n * esize])))
struct.pack_into('<I', new, H + 16, 0)
struct.pack_into('<I', new, H + 16, zlib.crc32(bytes(new[H:H + hs])))
changed = sum(a != b for a, b in zip(old, new))
open(sys.argv[2], 'wb').write(new)
print(f'new GPT ready ({changed} bytes differ)')
EOF
[ $rc = 3 ] && { rm -f "$old"; echo "nothing to do"; exit 0; }
[ $rc = 0 ] || exit $rc
echo "old GPT saved to $old"

adb push "$new" /tmp/gpt-new.bin >/dev/null
ash "umount /cache /data /sdcard 2>/dev/null; true"
ash "dd if=/tmp/gpt-new.bin of=$DISK bs=512 count=34 && sync"
[ "$(ash "dd if=$DISK bs=512 count=34 2>/dev/null | sha256sum" | cut -c1-64)" = "$(sha256sum "$new" | cut -c1-64)" ] \
    || { echo "GPT read-back mismatch; restore with: adb push $old /tmp/g.bin && adb shell dd if=/tmp/g.bin of=$DISK bs=512 count=34" >&2; exit 1; }
echo "GPT written and verified. Rebooting TWRP to load the new partition table..."
adb reboot recovery
adb wait-for-recovery
sleep 5
ash "umount /cache 2>/dev/null; make_ext4fs $CACHE >/dev/null && mount /cache && mkdir -p /cache/recovery"
echo "USERDATA is now $(( $(ash "blockdev --getsize64 /dev/block/mmcblk0p23") / 1048576 )) MiB; CACHE reformatted."
