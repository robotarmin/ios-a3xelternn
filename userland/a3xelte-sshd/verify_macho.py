#!/usr/bin/env python3
"""Check an A3XELTE iOS userland Mach-O before it goes into the root image.

  verify_macho.py BIN [BIN ...]

Fails unless the file is an arm64 MH_EXECUTE for iOS 16 with a code
signature, links only /usr/lib/libSystem.B.dylib, lays its segments out on
4 KiB boundaries and has no section alignment above 4 KiB.  The port maps
userland with 4 KiB pages; a 16 KiB-aligned object (the ld64 arm64 default)
is what this catches.
"""
import os
import struct
import sys

LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
LC_LOAD_DYLIB = 0xC
LC_ID_DYLIB = 0xD
LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_IPHONEOS = 0x25
LC_BUILD_VERSION = 0x32
DYLIB_COMMANDS = {
    0xC,          # LC_LOAD_DYLIB
    0x18 | 0x80000000,  # LC_LOAD_WEAK_DYLIB
    0x1F | 0x80000000,  # LC_REEXPORT_DYLIB
    0x20 | 0x80000000,  # LC_LAZY_LOAD_DYLIB
    0x23 | 0x80000000,  # LC_LOAD_UPWARD_DYLIB
}
PLATFORM_IOS = 2
PAGE = 4096
# /usr/lib dylibs that are part of the iOS dyld cache (system, not bundled).
SYSTEM_LIBS = {
    "libAccessibility.dylib", "libMobileGestalt.dylib", "libbz2.1.0.dylib",
    "libc++.1.dylib", "libc++abi.dylib", "libcompression.dylib",
    "libiconv.2.dylib", "libobjc.A.dylib", "libresolv.9.dylib",
    "libutil.dylib", "libz.1.dylib", "libarchive.2.dylib",
    "libxml2.2.dylib", "libsqlite3.dylib", "libedit.3.dylib",
    "libbsm.0.dylib",
}


def fail(msg):
    print("FAIL: " + msg, file=sys.stderr)
    return 1


def check(path, min_os, allow_system=False, stage_lib=None):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 32 or struct.unpack("<I", data[:4])[0] != 0xFEEDFACF:
        return fail(f"{path}: not a 64-bit little-endian Mach-O")
    cputype, _sub, filetype, ncmds, _size, _flags = struct.unpack(
        "<iiIIII", data[4:28])
    if cputype != 0x0100000C:
        return fail(f"{path}: cputype {cputype:#x} is not arm64")
    if filetype != 2:
        return fail(f"{path}: filetype {filetype} is not MH_EXECUTE")

    off = 32
    dylibs, alignments, platforms = [], [], []
    has_minos = None
    has_sig = False
    sig = None
    for _ in range(ncmds):
        if off + 8 > len(data):
            return fail(f"{path}: truncated load commands")
        cmd, cmdsize = struct.unpack("<II", data[off:off + 8])
        if cmdsize < 8 or off + cmdsize > len(data):
            return fail(f"{path}: bad load command size")
        if cmd in DYLIB_COMMANDS:
            name_off = struct.unpack("<I", data[off + 8:off + 12])[0]
            raw = data[off + name_off:off + cmdsize]
            dylibs.append(raw.split(b"\0", 1)[0].decode("utf-8", "replace"))
        elif cmd == LC_BUILD_VERSION:
            plat, minos, _sdk, _ntools = struct.unpack(
                "<IIII", data[off + 8:off + 24])
            platforms.append(plat)
            has_minos = minos
        elif cmd == LC_VERSION_MIN_IPHONEOS:
            has_minos = struct.unpack("<I", data[off + 8:off + 12])[0]
        elif cmd == LC_CODE_SIGNATURE:
            has_sig = True
            sig = struct.unpack("<II", data[off + 8:off + 16])
        elif cmd == LC_SEGMENT_64:
            vmaddr, vmsize, fileoff, filesize = struct.unpack(
                "<QQQQ", data[off + 24:off + 56])
            nsects = struct.unpack("<I", data[off + 64:off + 68])[0]
            if vmaddr % PAGE or fileoff % PAGE:
                return fail(f"{path}: segment at vmaddr {vmaddr:#x} / "
                            f"fileoff {fileoff:#x} is not 4 KiB aligned")
            if vmsize % PAGE:
                return fail(f"{path}: segment vmsize {vmsize:#x} is not a "
                            "4 KiB multiple")
            for i in range(nsects):
                base = off + 72 + i * 80
                sect = data[base:base + 80]
                if len(sect) < 80:
                    return fail(f"{path}: truncated section table")
                name = sect[:16].split(b"\0", 1)[0].decode("ascii", "replace")
                align = struct.unpack("<I", sect[52:56])[0]
                alignments.append((name, align))
        off += cmdsize

    if not has_sig:
        return fail(f"{path}: no LC_CODE_SIGNATURE")
    dataoff, datasize = sig
    sb = data[dataoff:dataoff + datasize]
    if len(sb) < 12 or struct.unpack(">I", sb[:4])[0] != 0xFADE0CC0:
        return fail(f"{path}: malformed code signature SuperBlob")
    _magic, _length, count = struct.unpack(">III", sb[:12])
    page_size_log2 = None
    for i in range(count):
        slot = sb[12 + i * 8:20 + i * 8]
        if len(slot) < 8:
            break
        ctype, cdoff = struct.unpack(">II", slot)
        if ctype != 0:       # CSSLOT_CODEDIRECTORY
            continue
        cd = sb[cdoff:]
        if len(cd) < 40 or struct.unpack(">I", cd[:4])[0] != 0xFADE0C02:
            return fail(f"{path}: malformed CodeDirectory")
        page_size_log2 = cd[39]
    if page_size_log2 != 12:
        return fail(f"{path}: code signature page size is "
                    f"2**{page_size_log2}, not 2**12 "
                    "(sign with codesign --pagesize 4096)")
    def allowed(dep):
        if dep == "/usr/lib/libSystem.B.dylib":
            return True
        if not allow_system:
            return False
        if dep.startswith("/System/Library/"):
            return True
        if dep.startswith("/usr/lib/"):
            name = os.path.basename(dep)
            if name in SYSTEM_LIBS:
                return True
            if stage_lib is None:
                return True
            return os.path.exists(os.path.join(stage_lib, name))
        return False
    bad_dylibs = [d for d in dylibs if not allowed(d)]
    if bad_dylibs:
        return fail(f"{path}: links {', '.join(bad_dylibs)} "
                    "(only libSystem.B.dylib allowed)")
    if PLATFORM_IOS not in platforms:
        return fail(f"{path}: no LC_BUILD_VERSION for iOS (platform 2)")
    if has_minos is None or has_minos < min_os:
        return fail(f"{path}: minos {has_minos!r} is below {min_os >> 16}.0")
    bad_align = [(n, a) for n, a in alignments if a > 12]
    if bad_align:
        names = ", ".join(f"{n}=2**{a}" for n, a in bad_align)
        return fail(f"{path}: section alignment above 2**12 ({names}); "
                    "rebuild with -Wl,-segalign,0x1000")
    if not alignments:
        return fail(f"{path}: no sections")
    return 0


def main(argv):
    min_os = 16 * 0x10000
    allow_system = False
    stage_lib = None
    files = []
    i = 1
    while i < len(argv):
        if argv[i] == "--min-os":
            if i + 1 >= len(argv):
                return 2
            parts = [int(p) for p in argv[i + 1].split(".")]
            while len(parts) < 3:
                parts.append(0)
            min_os = (parts[0] << 16) | (parts[1] << 8) | parts[2]
            i += 2
            continue
        if argv[i] == "--allow-system":
            allow_system = True
            i += 1
            continue
        if argv[i] == "--stage-lib":
            if i + 1 >= len(argv):
                return 2
            stage_lib = argv[i + 1]
            i += 2
            continue
        files.append(argv[i])
        i += 1
    if not files:
        print(__doc__, file=sys.stderr)
        return 2
    rc = 0
    for path in files:
        if check(path, min_os, allow_system, stage_lib) == 0:
            print(f"ok {path}")
        else:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
