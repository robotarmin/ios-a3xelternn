#!/bin/sh
# a3xelte-capture-a1.sh NAME - after an A1/A2 run, phone back in TWRP: save evidence to
# hwlogs/NAME-<timestamp>/ (raw last_kmsg, decoded A1 probe or A2 loader record, S-Boot lines),
# then mask identifiers. Read-only on the phone.
set -eu
name=${1:?usage: $0 NAME (e.g. a1-probe)}
cd "$(dirname "$0")/.."
[ "$(adb get-state 2>/dev/null)" = recovery ] || { echo "phone is not in TWRP" >&2; exit 1; }
d=hwlogs/$name-$(date +%Y%m%d-%H%M%S)
mkdir -p "$d"
adb exec-out cat /proc/last_kmsg > "$d/last_kmsg.txt"
adb shell cat /proc/cmdline | tr -d '\r' > "$d/proc_cmdline.txt"
# A4+: patch 0110's console ring in the first 8,193 sectors of SYSTEM p20 (a5log=1)
if adb exec-out 'dd if=/dev/block/mmcblk0p20 bs=512 count=1 2>/dev/null' | grep -q -a A5XLOG1; then
    adb exec-out 'dd if=/dev/block/mmcblk0p20 bs=512 count=8193 2>/dev/null' > "$d/system_log.bin"
    python3 -I tools/a5xelte-log.py "$d/system_log.bin" "$d/system_log.txt" || true
    rm -f "$d/system_log.bin"
fi
# decode before masking, so the scrubber cannot alter the binary record
python3 -I tools/a3xelte-read-probe-log.py "$d/last_kmsg.txt" > "$d/probe_record.txt" 2>&1 || true
python3 -I tools/a3xelte-read-xnu-log.py "$d/last_kmsg.txt" > "$d/xnu_record.txt" 2>&1 || true
python3 -I tools/a3xelte-scrub-ids.py "$d"
grep -a -n -E 'RST_STAT|SW_RST|PINRST|WDT|reset|Starting kernel|hw_rev|sign|INFORM|recovery' \
    "$d/last_kmsg.txt" | grep -a -v '^\s*$' | tail -n 80 > "$d/sboot_lines.txt" || true
echo "saved $d"
cat "$d/probe_record.txt" "$d/xnu_record.txt"
