#!/usr/bin/env bash
# backup_partitions.sh - READ-ONLY full eMMC backup of SM-A310F from TWRP.
#
# Phone must be booted into TWRP and visible to `adb devices` as "recovery".
# This script only ever READS from the phone (dd if=... to stdout). It contains
# no write to any device node. Output: backups/<timestamp>/ on this PC.
#
#   tools/a3xelte-backup-partitions.sh            # every partition, incl. USERDATA (~12 GB)
#   tools/a3xelte-backup-partitions.sh --no-userdata   # also skips SYSTEM (both empty here)
#
# See docs/a3xelte-recovery.md section 2 for the full procedure.
set -euo pipefail

BYNAME=/dev/block/platform/13540000.dwmmc0/by-name   # fstab.samsungexynos7580:8
SKIP_USERDATA=0
[ "${1:-}" = "--no-userdata" ] && SKIP_USERDATA=1

die() { echo "ERROR: $*" >&2; exit 1; }
ash() { adb shell "$@" | tr -d '\r'; }          # adb shell adds CR on old adbd

command -v adb >/dev/null || die "adb not installed"
state=$(adb get-state 2>/dev/null || true)
[ "$state" = "recovery" ] || die "phone not in TWRP (adb get-state says '$state')"

dev=$(ash getprop ro.product.device)
case "$dev" in
  a3xelte*) ;;
  *) die "ro.product.device='$dev', expected a3xelte*. Refusing." ;;
esac

ash "ls $BYNAME >/dev/null" || die "$BYNAME not found in TWRP"

HASH=""
for h in sha256sum md5sum; do
  if ash "command -v $h >/dev/null 2>&1 && echo yes" | grep -q yes; then HASH=$h; break; fi
done
[ -n "$HASH" ] || die "neither sha256sum nor md5sum available in TWRP"
HOSTHASH=$HASH

ts=$(date +%Y%m%d-%H%M%S)
out="$(cd "$(dirname "$0")/.." && pwd)/backups/$ts"
mkdir -p "$out"
echo "Backing up to $out (hash: $HASH)"

# --- inventory ---
ash "ls -l $BYNAME/"            > "$out/by-name.txt"
ash "cat /proc/partitions"      > "$out/proc_partitions.txt"
ash "getprop"                   > "$out/getprop.txt"
ash "cat /proc/cmdline"         > "$out/proc_cmdline.txt"

names=$(ash "ls $BYNAME/")
need=0
for n in $names; do
  [ "$n" = "USERDATA" ] && [ $SKIP_USERDATA = 1 ] && continue
  s=$(ash "blockdev --getsize64 $BYNAME/$n")
  need=$((need + s))
done
free=$(df -B1 --output=avail "$out" | tail -1)
echo "Need ~$((need / 1048576)) MiB, have $((free / 1048576)) MiB free"
[ "$free" -gt $((need + 1073741824)) ] || die "not enough disk space on this PC"

dump() {  # <device-node> <outfile>
  local node=$1 f=$2 dh hh
  echo "  reading $node -> $(basename "$f")"
  adb exec-out "dd if=$node bs=1048576 2>/dev/null" > "$f"
  dh=$(ash "$HASH $node" | awk '{print $1}')
  hh=$($HOSTHASH "$f" | awk '{print $1}')
  if [ "$dh" != "$hh" ]; then
    echo "MISMATCH $(basename "$f") device=$dh host=$hh" | tee -a "$out/ERRORS.txt"
    return 1
  fi
  echo "$hh  $(basename "$f")" >> "$out/$(echo $HASH | tr a-z A-Z)S"
}

fail=0
for n in $names; do
  if [ "$n" = "USERDATA" ] && [ $SKIP_USERDATA = 1 ]; then
    echo "  skipping USERDATA (--no-userdata)"; continue
  fi
  if [ "$n" = "SYSTEM" ] && [ $SKIP_USERDATA = 1 ]; then
    echo "  skipping SYSTEM (--no-userdata: no OS installed)"; continue
  fi
  dump "$BYNAME/$n" "$out/$n.img" || fail=1
done

# eMMC hardware boot areas (the bootloader may live here). Read-only.
for b in mmcblk0boot0 mmcblk0boot1; do
  if ash "[ -b /dev/block/$b ] && echo yes" | grep -q yes; then
    dump "/dev/block/$b" "$out/$b.img" || fail=1
  fi
done

# Partition table area: first 8 MiB of the user area (GPT/PIT live here).
echo "  reading first 8 MiB of mmcblk0 -> disk_head_8M.img"
adb exec-out "dd if=/dev/block/mmcblk0 bs=1048576 count=8 2>/dev/null" > "$out/disk_head_8M.img"
$HOSTHASH "$out/disk_head_8M.img" >> "$out/$(echo $HASH | tr a-z A-Z)S.host-only"

# Backup GPT: last 1 MiB of the user area (a repartition rewrites it too).
sectors=$(ash "cat /sys/block/mmcblk0/size")
skip=$(( sectors / 2048 - 1 ))
echo "  reading last 1 MiB of mmcblk0 (from MiB $skip) -> disk_tail_1M.img"
adb exec-out "dd if=/dev/block/mmcblk0 bs=1048576 skip=$skip count=1 2>/dev/null" > "$out/disk_tail_1M.img"
echo "$sectors" > "$out/mmcblk0_sectors.txt"
$HOSTHASH "$out/disk_tail_1M.img" >> "$out/$(echo $HASH | tr a-z A-Z)S.host-only"
ash "for d in /sys/block/mmcblk0/mmcblk0p*; do echo \${d##*p} \$(grep PARTNAME \$d/uevent) \$(cat \$d/start) \$(cat \$d/size); done" > "$out/partition_geometry.txt"

if [ $fail = 0 ]; then
  echo "OK: all partitions verified against on-device $HASH."
else
  echo "SOME DUMPS FAILED - see $out/ERRORS.txt. Do NOT flash anything yet." >&2
  exit 1
fi
echo "Now copy $out to a second disk (USB stick / another PC). See RECOVERY.md 2.4."
