#!/bin/sh
# Runs on the phone (traced LineageOS kernel + TWRP ramdisk). Starts Samsung's bcmdhd the way
# the boot-39-era TWRP test did, then dumps the registers that define the working Wi-Fi bus.
# Output: /tmp/wtrace/{dmesg.txt,regs.txt}
set -u
O=/tmp/wtrace; mkdir -p $O
for d in /vendor/etc/wifi /system/etc/wifi; do mkdir -p $d; cp /tmp/bcmdhd_sta.bin /tmp/nvram_net.txt $d/; done
DM=$(command -v devmem || echo "busybox devmem")
rd() { printf '%s %s %s\n' "$1" "$2" "$($DM $2 32 2>&1)"; }
dump() { # name base count(words)
  i=0; while [ $i -lt $3 ]; do a=$(printf '0x%x' $(( $2 + i*4 ))); rd "$1" $a; i=$((i+1)); done; }
snap() {
  echo "== $1"
  rd TOP_MUX_FSYS1 0x10010224; rd TOP_MUXEN_FSYS1 0x10010324; rd TOP_MUXST_FSYS1 0x10010424
  rd TOP_DIV_FSYS1 0x10010624; rd TOP_DIVST_FSYS1 0x10010724; rd TOP_EN_SCLK_FSYS 0x10010a00
  dump TOP_PLLS 0x10010000 8
  dump FSYS 0x13730000 4
  rd FSYS_EN_ACLK0 0x13730800; rd FSYS_EN_SCLK 0x13730a00
  dump GPR2 0x13750040 6; dump GPR3 0x13750060 6; dump GPD1 0x139c00e0 6
  dump DWMMC1 0x13550000 40
  rd DWMMC1_CLKSEL 0x135500a8; rd DWMMC1_DDR200 0x13550110; rd DWMMC1_MPSBEGIN 0x13551000
}
dmesg -c > $O/dmesg-before.txt
cat /proc/kmsg > $O/kmsg.txt &
KP=$!
snap before > $O/regs.txt
cat /proc/deferred_initcalls > $O/initcalls.txt 2>&1
sleep 3
ifconfig wlan0 up >> $O/initcalls.txt 2>&1
sleep 5
ifconfig wlan0 >> $O/initcalls.txt 2>&1
snap after-up >> $O/regs.txt
dmesg > $O/dmesg.txt
sleep 2; kill $KP
mount -t debugfs none /sys/kernel/debug 2>/dev/null
cat /sys/kernel/debug/clk/clk_summary > $O/clk_summary.txt 2>&1
cat /sys/kernel/debug/mmc1/ios > $O/mmc1-ios.txt 2>&1
echo done $(grep -c DWT $O/kmsg.txt) trace lines
