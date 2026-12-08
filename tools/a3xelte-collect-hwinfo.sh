#!/usr/bin/env bash
# collect_hwinfo.sh - READ-ONLY hardware facts from a running Linux on the phone
# (TWRP is fine: it is a real Linux kernel on this exact board, booted by S-Boot).
# Resolves several UNKNOWN entries in docs/a3xelte-hardware.md. Writes hwlogs/m0-hwinfo-<ts>/.
set -euo pipefail
die() { echo "ERROR: $*" >&2; exit 1; }
ash() { adb shell "$@" 2>&1 | tr -d '\r'; }

state=$(adb get-state 2>/dev/null || true)
case "$state" in recovery|device) ;; *) die "no adb device (state '$state')";; esac

ts=$(date +%Y%m%d-%H%M%S)
out="$(cd "$(dirname "$0")/.." && pwd)/hwlogs/m0-hwinfo-$ts"
mkdir -p "$out"
echo "adb state: $state" > "$out/README.txt"
date -Is >> "$out/README.txt"

# These logs get committed: strip device identifiers (serial, IMEI, MACs, ...).
redact() {
  sed -E \
    -e 's/^(\[[^]]*(serial|imei|meid|iccid|imsi|macaddr|mac_addr)[^]]*\]: \[).*\]$/\1REDACTED]/I' \
    -e 's/([a-z0-9_.]*(serial|imei|meid|iccid|imsi)[a-z0-9_.]*=)[^ ]+/\1REDACTED/Ig' \
    -e 's/([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}/XX:XX:XX:XX:XX:XX/g'
}
grab() { echo "  $1"; ash "$2" | redact > "$out/$1.txt" || true; }

grab getprop            "getprop"
grab uname              "uname -a"
grab proc_cmdline       "cat /proc/cmdline"                       # what S-Boot passed
grab proc_cpuinfo       "cat /proc/cpuinfo"
grab proc_iomem         "cat /proc/iomem"                         # real RAM layout
grab proc_meminfo       "cat /proc/meminfo"
grab proc_interrupts    "cat /proc/interrupts"
grab proc_partitions    "cat /proc/partitions"
grab by_name            "ls -l /dev/block/platform/13540000.dwmmc0/by-name/"
grab dmesg              "dmesg"
grab last_kmsg          "cat /proc/last_kmsg 2>/dev/null || echo none"
grab dt_model           "cat /proc/device-tree/model; echo"
grab dt_bootargs        "cat /proc/device-tree/chosen/bootargs; echo"
grab dt_memory_reg      "for f in /proc/device-tree/memory*/reg; do echo \$f; hexdump -C \$f; done"
grab dt_hwrev           "hexdump -C /proc/device-tree/model_info-hw_rev"
grab cpufreq            "for c in /sys/devices/system/cpu/cpu[0-9]*; do echo \$c; cat \$c/cpufreq/cpuinfo_max_freq \$c/cpufreq/scaling_cur_freq 2>/dev/null; done"
grab mmc_hosts          "for h in /sys/class/mmc_host/mmc*; do echo == \$h; readlink -f \$h; for c in \$h/mmc*:*; do echo \$c; cat \$c/name \$c/type \$c/cid 2>/dev/null; done; done"
grab fb                 "cat /sys/class/graphics/fb0/virtual_size /sys/class/graphics/fb0/bits_per_pixel /sys/class/graphics/fb0/stride 2>/dev/null"
grab sysfs_fdt_present  "ls -l /sys/firmware/fdt 2>&1"
grab twrp_version       "getprop ro.twrp.version; getprop ro.bootloader"

# --- No-UART feedback channels (memory that survives a warm reset, reset reason) ---
grab reset_reason       "cat /proc/reset_reason 2>&1"
grab pstore             "mount | grep -i pstore; ls -la /sys/fs/pstore 2>&1; for f in /sys/fs/pstore/*; do echo \"== \$f\"; head -c 4096 \"\$f\"; echo; done"
grab dmesg_debugmem     "dmesg | grep -iE 'snapshot|ess_|ess |pstore|ramoops|sec_debug|last_kmsg|reset|reserved|memblock|cma'"
grab kconfig            "zcat /proc/config.gz 2>/dev/null || echo 'no /proc/config.gz'"
grab devmem             "ls -l /dev/mem 2>&1; for t in devmem busybox toybox; do command -v \$t; done"

# --- Display (M1 has to signal on the screen) ---
grab dmesg_display      "dmesg | grep -iE 'decon|dsim|panel|s6e3|lcd|fb[0-9]|mdnie|iovmm|sysmmu|psr'"
grab display_sysfs      "for f in /sys/class/graphics/fb0/*; do [ -f \"\$f\" ] && echo \"\$f: \$(cat \"\$f\" 2>/dev/null | head -c 300)\"; done; ls -la /sys/class/lcd/ 2>&1; for f in /sys/class/lcd/*/*; do [ -f \"\$f\" ] && echo \"\$f: \$(cat \"\$f\" 2>/dev/null | head -c 200)\"; done"

# Raw device tree as S-Boot handed it over (only exists on newer kernels).
if ash "[ -r /sys/firmware/fdt ] && echo yes" | grep -q yes; then
  adb exec-out "cat /sys/firmware/fdt" > "$out/sboot_fdt.dtb"
fi
# Device tree as a file tree (3.10 kernels expose /proc/device-tree).
adb exec-out "cd /proc/device-tree && tar -cf - . 2>/dev/null" > "$out/proc_device_tree.tar" || true
[ -s "$out/proc_device_tree.tar" ] || rm -f "$out/proc_device_tree.tar"

python3 -I "$(dirname "$0")/a3xelte-scrub-ids.py" "$out" || { echo "SCRUB FAILED - do not commit $out" >&2; exit 1; }
echo "Done: $out"
echo "Commit hwlogs/ (it contains no partition images). Paste me the folder name."
