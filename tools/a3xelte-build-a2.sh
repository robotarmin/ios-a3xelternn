#!/bin/sh
# Build the milestone A2 BOOT image (host only; never touches the phone).
#   tools/a3xelte-build-a2.sh KERNEL [OUT_DIR]
# KERNEL: kernel.development.a5xelte from the xnu.yml CI artifact (MACHINE_CONFIG=A5XELTE,
# series xnu/a3xelte-series.txt). Writes OUT_DIR/{a3xelte.adt,payload.bin,boot-a2-xnu.img}.
# The command line must not enable storage writes (rule 1): emmcwrite and a5log are refused unless
# A4=1 (milestone A4, owner-approved: emmcwrite only with emmcroot=USERDATA, a5log = SYSTEM ring). -noprogress: the macOS-target XNU otherwise asserts in pe_init.c:314 (no video size in boot_args).
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
kernel=$1
out=${2:-$root/out/a2}
cmdline=${A2_CMDLINE:-debug=0xc serial=3 cpus=4 keepsyms=1 -noprogress}
# Storage writes need emmcwrite=1 (USERDATA root) or a5log (SYSTEM ring): refused until the
# milestone that writes those partitions. emmcprobe/emmcroot alone are read-only
# (bsd/dev/a5xelte_emmc.c: emmc_write_sector refuses without those flags).
case " $cmdline" in
    *emmcwrite*|*a5log*)
        [ "${A4:-0}" = 1 ] || { echo "refused: storage-write boot-arg in '$cmdline' (A4=1 to allow)" >&2; exit 1; }
        case " $cmdline " in
            *emmcwrite*) case " $cmdline " in *" emmcroot=USERDATA "*) ;; *)
                echo "refused: emmcwrite without emmcroot=USERDATA" >&2; exit 1 ;; esac ;;
        esac
        echo "A4: storage writes enabled (USERDATA root and/or SYSTEM log ring)" >&2 ;;
esac
python3 "$root/tools/a3xelte-check-lse.py" "$kernel" || { echo "refused: kernel has LSE atomics (A53 traps them)" >&2; exit 1; }
mkdir -p "$out"
sh "$root/shim/a3xelte/build-xnu-boot.sh"
# Wi-Fi MAC for en0 (a3wifi=1): the phone's own, read from EFS (/efs/wifi/.mac.info) into the
# ignored ${A3_WIFI_DIR:-out/wifi-fw}/mac.txt; without it the kernel picks a random address.
wifimac=${A3_WIFI_DIR:-$root/out/wifi-fw}/mac.txt
python3 "$root/tools/mkadt_a3xelte.py" "$out/a3xelte.adt" ${A3_DRAM:+--dram "$A3_DRAM"} \
    $( [ -f "$wifimac" ] && printf -- '--wifi-mac %s' "$wifimac" )   # A3_DRAM=BASE:SIZE (hex)
# A2_RAMDISK=IMAGE: HFS+ RAM disk for rd=md0 (mkpayload adds /chosen/memory-map/RAMDisk).
# Wi-Fi (a3wifi=1): firmware/NVRAM from the LineageOS vendor tree and an optional network
# config ("ssid=..." / "psk=..." lines) ride in the payload; out/ is git-ignored.
wifi=${A3_WIFI_DIR:-$root/out/wifi-fw}
set --
case " $cmdline " in *" a3wifi=1 "*)
    [ -f "$wifi/bcmdhd_sta.bin" ] && set -- "$@" --blob "A3WiFiFW=$wifi/bcmdhd_sta.bin"
    [ -f "$wifi/nvram_net.txt" ] && set -- "$@" --blob "A3WiFiNV=$wifi/nvram_net.txt"
    [ -f "$wifi/a3wifi.conf" ] && set -- "$@" --blob "A3WiFiCfg=$wifi/a3wifi.conf"
    echo "Wi-Fi blobs: $*" | sed 's/=[^ ]*a3wifi.conf/=(network config)/' >&2 ;;
esac
python3 "$root/tools/mkpayload.py" "$kernel" "$out/a3xelte.adt" "$out/payload.bin" --cmdline "$cmdline" \
    ${A2_RAMDISK:+--ramdisk "$A2_RAMDISK"} "$@"
python3 "$root/tools/a3xelte-pack-probe.py" --ramdisk "$out/payload.bin" \
    "$root/stock/boot-stock.img" "$root/shim/a3xelte/out/xnu/Image" "$out/boot-a2-xnu.img"
python3 - "$out/payload.bin" <<'PY'
import struct, sys
p = open(sys.argv[1], 'rb').read()
magic, ver, nsegs = struct.unpack_from('<8sII', p, 0)
vb, entry, adt_off, adt_size, kend, phys, mem = struct.unpack_from('<7Q', p, 0x10)
cl = p[0x48:0x48 + 608].split(b'\0')[0].decode()
assert magic == b'SWEETXNU' and ver == 1
assert 0x68000000 <= phys and phys + mem <= 0x90000000, (hex(phys), hex(mem))
kernel_pa_end = phys + (kend - vb)  # includes the RAM disk segment when present
assert kernel_pa_end + adt_size + 0x2000 < phys + mem
print(f'payload: {len(p)} bytes, {nsegs} segs, entry PA {phys + entry - vb:#x}, '
      f'kernel end PA {kernel_pa_end:#x}, cmdline "{cl}"')
PY
sha256sum "$out/boot-a2-xnu.img"
