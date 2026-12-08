#!/bin/sh
# Build the a3xelte (SM-A310F) milestone A1 probe Images. Host only; no device write.
#   out/probe/Image  probe: capture, then reboot to TWRP through the PMU
#   out/hold/Image   hold:  capture, then hang so the armed watchdog must reset
# Reuses the A5 4 KiB table builder, linker script and toolchain selection.
set -eu
cd "$(dirname "$0")"
A5=../a5xelte
. "$A5/toolchain.sh"
CFLAGS="$A5_TARGET_FLAGS -ffreestanding -fno-builtin -fno-stack-protector -fno-pic -fno-pie -nostdlib \
    -fno-asynchronous-unwind-tables -fno-tree-loop-distribute-patterns -mgeneral-regs-only \
    -march=armv8-a -mstrict-align"
for variant in probe hold; do
    hold=0; [ "$variant" = hold ] && hold=1
    o=out/$variant
    mkdir -p "$o"
    "$CC" $CFLAGS -c probe4k.S -o "$o/probe4k.o"
    "$CC" $CFLAGS -Wall -Wextra -Werror -O2 -DA3_PROBE_HOLD=$hold -c a3_probe.c -o "$o/a3_probe.o"
    "$CC" $CFLAGS -Wall -Wextra -Werror -O2 -c "$A5/mmu4k.c" -o "$o/mmu4k.o"
    "$LD" -static -T "$A5/probe4k.ld" --build-id=none "$o/probe4k.o" "$o/a3_probe.o" "$o/mmu4k.o" \
        -o "$o/probe4k.elf"
    "$OBJCOPY" -O binary "$o/probe4k.elf" "$o/Image"
    python3 - "$o/Image" <<'PY'
import struct, sys
from pathlib import Path
p = Path(sys.argv[1]).read_bytes()
assert len(p) < 0x1F0000, "Image must stay inside one 2 MiB block (mmu4k.c)"
assert p[56:60] == b"ARMd"
assert struct.unpack_from("<Q", p, 8)[0] == 0x205000
assert struct.unpack_from("<Q", p, 16)[0] == 0
print(f"{sys.argv[1]}: {len(p)} bytes; legacy Samsung Image header OK")
PY
done
