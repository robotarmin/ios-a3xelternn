#!/usr/bin/env python3
"""Audit the userland binaries against the phone's dyld shared cache.

usage: a3xelte-ios-symbol-audit.py CACHE_GLOB BIN...

The macOS runner always has the newest iPhoneOS SDK.  Its libSystem.tbd
exports symbols that the phone's 20H392 (iOS 16.7.16) libSystem does not have
(e.g. strchrnul); the link succeeds, the chained-fixup GOT slot stays 0 and
the binary crashes with pc=0 the first time it calls one.  This script fails
if any undefined symbol of BIN is absent from the cache.

CACHE_GLOB is a shell glob, e.g. 'out/ipsw/dyld/dyld_shared_cache_arm64*'.
Symbols are matched as whole words in the raw cache files; the cache stores
the export names verbatim.
"""
import glob
import pathlib
import struct
import subprocess
import sys
import tempfile


def undefined(path):
    data = pathlib.Path(path).read_bytes()
    if struct.unpack("<I", data[:4])[0] != 0xFEEDFACF:
        raise SystemExit(f"{path}: not a 64-bit Mach-O")
    ncmds = struct.unpack("<I", data[16:20])[0]
    off = 32
    symtab = None
    for _ in range(ncmds):
        cmd, size = struct.unpack("<II", data[off:off + 8])
        if cmd == 0x2:      # LC_SYMTAB
            symtab = struct.unpack("<IIII", data[off + 8:off + 24])
        off += size
    if symtab is None:
        raise SystemExit(f"{path}: no LC_SYMTAB")
    symoff, nsyms, stroff, strsize = symtab
    strs = data[stroff:stroff + strsize]
    out = set()
    for i in range(nsyms):
        entry = data[symoff + i * 16:symoff + (i + 1) * 16]
        strx, ntype, _nsect, _ndesc, nvalue = struct.unpack("<IBBhQ", entry)
        if (ntype & 0x0E) == 0 and nvalue == 0:   # N_UNDF
            name = strs[strx:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name:
                out.add(name)
    return out


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    caches = glob.glob(argv[1])
    if not caches:
        raise SystemExit(f"no cache files match {argv[1]}")
    names = set()
    for b in argv[2:]:
        names |= undefined(b)
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write("\n".join(sorted(names)) + "\n")
        patfile = f.name
    try:
        found = set()
        for cache in caches:
            p = subprocess.run(
                ["grep", "-a", "-o", "-F", "-w", "-h", "-f", patfile, cache],
                capture_output=True)
            found.update(x for x in p.stdout.decode("utf-8", "replace").split())
    finally:
        pathlib.Path(patfile).unlink()
    missing = sorted(names - found)
    for name in missing:
        print(f"missing from the phone's cache: {name}")
    print(f"{len(names)} undefined symbols, {len(missing)} missing")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
