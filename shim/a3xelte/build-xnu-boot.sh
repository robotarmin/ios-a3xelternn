#!/bin/sh
# Build the a3xelte (SM-A310F) milestone A2 XNU loader Image. Host only; no device write.
# Output: out/xnu/Image. Toolchain selection: toolchain.sh; FDT parser: ../fdt.c.
set -eu
cd "$(dirname "$0")"
. ./toolchain.sh
o=out/xnu
mkdir -p "$o"
# S-Boot enters with SCTLR_EL1.A=1 and M=0 (A1: SCTLR 0x30c5183e), so no unaligned accesses.
CFLAGS="-c -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-pic -fno-pie -nostdlib \
    -fno-asynchronous-unwind-tables -fno-tree-loop-distribute-patterns -mgeneral-regs-only \
    -mstrict-align -march=armv8-a -Wall -Wextra -Werror"
"$CC" $A5_TARGET_FLAGS $CFLAGS xnu_boot.S -o "$o/xnu_boot.o"
"$CC" $A5_TARGET_FLAGS $CFLAGS xnu_boot.c -o "$o/xnu_boot_c.o"
# Boot logo: ProgressUI's apple-logo@2x~iphone.png copied from the iOS root into
# out/bootlogo/ (Apple's image: never in git). Missing -> black boot screen.
python3 ../../tools/a3xelte-bootlogo.py "${A3_BOOTLOGO:-../../out/bootlogo/apple-logo@2x~iphone.png}" \
    "$o/bootlogo.h"
"$CC" $A5_TARGET_FLAGS $CFLAGS -I"$o" display_console.c -o "$o/display_console.o"
"$CC" $A5_TARGET_FLAGS $CFLAGS ../fdt.c -o "$o/fdt.o"
"$LD" -static -T xnu_boot.ld --build-id=none "$o/xnu_boot.o" "$o/xnu_boot_c.o" \
    "$o/display_console.o" "$o/fdt.o" -o "$o/xnu_boot.elf"
"$OBJCOPY" -O binary "$o/xnu_boot.elf" "$o/Image"
python3 - "$o/Image" <<'PY'
import struct, sys
from pathlib import Path
p = Path(sys.argv[1]).read_bytes()
assert p[56:60] == b"ARMd"
assert struct.unpack_from("<Q", p, 8)[0] == 0x205000
assert struct.unpack_from("<Q", p, 16)[0] == 0
assert b"A3XELTE XNU" in p
print(f"{sys.argv[1]}: {len(p)} bytes; legacy Samsung Image header OK")
PY
