#!/usr/bin/env python3
"""a3xelte-pit.py - read and (optionally) resize the SM-A310F PIT. Host only.

  a3xelte-pit.py show PIT                      print the entries
  a3xelte-pit.py resize PIT OUT --system MIB --hidden MIB
                                               SYSTEM/HIDDEN shrink, CACHE moves, USERDATA
                                               (count 0 = rest of eMMC) grows

PIT format (Samsung, as used by Heimdall): u32 magic 0x12349876, u32 entry count,
20 bytes header text ("COM_TAR2LSI7580" on this phone), then 132-byte entries:
9 x u32 (binary type, device type, identifier, attributes, update attributes,
block start, block count, file offset, file size), name[32], flash file[32], fota[32].
Observed on our eMMC at byte 0x4400 (PIT entry: start 34, 16 sectors).

resize changes only entries SYSTEM, CACHE, HIDDEN, USERDATA (identifiers 20-23,
the last four, contiguous at the end of the disk). Every other entry and the
header stay byte-identical; this is checked before writing OUT.
"""
import argparse
import struct
import sys

MAGIC = 0x12349876
ENTRY = 132
HDR = 28
TAIL = ("SYSTEM", "CACHE", "HIDDEN", "USERDATA")
ALIGN = 8192  # sectors = 4 MiB, as every stock boundary here


def parse(blob):
    magic, count = struct.unpack_from("<II", blob, 0)
    if magic != MAGIC or not 1 <= count <= 64 or HDR + count * ENTRY > len(blob):
        sys.exit("not a PIT (magic/count)")
    out = []
    for i in range(count):
        e = blob[HDR + i * ENTRY:HDR + (i + 1) * ENTRY]
        f = list(struct.unpack_from("<9I", e, 0))
        name = e[36:68].split(b"\0")[0].decode()
        out.append({"fields": f, "name": name, "raw": e})
    return out


def show(entries):
    for e in entries:
        f = e["fields"]
        mib = f"{f[6] // 2048} MiB" if f[6] else "rest of disk"
        print(f"{f[2]:3} {e['name']:12} start={f[5]:9} count={f[6]:9} ({mib})")


def resize(blob, system_mib, hidden_mib):
    entries = parse(blob)
    names = [e["name"] for e in entries]
    if tuple(names[-4:]) != TAIL:
        sys.exit(f"last four entries are {names[-4:]}, expected {TAIL}")
    sysent, cache, hidden, user = entries[-4:]
    if user["fields"][6] != 0:
        sys.exit("USERDATA count is not 0 (rest of disk); layout differs from the one this tool knows")
    for a, b in ((sysent, cache), (cache, hidden), (hidden, user)):
        if a["fields"][5] + a["fields"][6] != b["fields"][5]:
            sys.exit(f"{a['name']} and {b['name']} are not contiguous")
    sys_count, hid_count = system_mib * 2048, hidden_mib * 2048
    if sys_count % ALIGN or hid_count % ALIGN or not sys_count or not hid_count:
        sys.exit("sizes must be non-zero multiples of 4 MiB")
    if sys_count > sysent["fields"][6] or hid_count > hidden["fields"][6]:
        sys.exit("this tool only shrinks SYSTEM and HIDDEN")
    start = sysent["fields"][5]
    plan = [(sysent, start, sys_count)]
    start += sys_count
    plan.append((cache, start, cache["fields"][6]))
    start += cache["fields"][6]
    plan.append((hidden, start, hid_count))
    start += hid_count
    plan.append((user, start, 0))
    out = bytearray(blob)
    for e, s, c in plan:
        i = entries.index(e)
        struct.pack_into("<II", out, HDR + i * ENTRY + 20, s, c)
    new = parse(bytes(out))
    if out[:HDR] != blob[:HDR]:
        sys.exit("header changed")
    for old, cur in zip(entries[:-4], new[:-4]):
        if old["raw"] != cur["raw"]:
            sys.exit(f"entry {old['name']} changed")
    for old, cur in zip(entries[-4:], new[-4:]):
        a, b = old["raw"], cur["raw"]
        if a[:20] != b[:20] or a[28:] != b[28:]:
            sys.exit(f"entry {old['name']} changed outside start/count")
    if len(out) != len(blob):
        sys.exit("size changed")
    return bytes(out), new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("pit")
    r = sub.add_parser("resize")
    r.add_argument("pit")
    r.add_argument("out")
    r.add_argument("--system", type=int, required=True, help="new SYSTEM size, MiB")
    r.add_argument("--hidden", type=int, required=True, help="new HIDDEN size, MiB")
    r.add_argument("--disk-sectors", type=int, help="eMMC user area size, to print USERDATA's size")
    a = ap.parse_args()
    blob = open(a.pit, "rb").read()
    if a.cmd == "show":
        show(parse(blob))
        return
    out, new = resize(blob, a.system, a.hidden)
    show(new)
    if a.disk_sectors:
        # GPT keeps 33 sectors at the end for its backup copy.
        user_sectors = a.disk_sectors - 33 - new[-1]["fields"][5]
        print(f"USERDATA would be about {user_sectors} sectors ({user_sectors // 2048} MiB)")
    open(a.out, "wb").write(out)
    print(f"wrote {a.out} ({len(out)} bytes); only SYSTEM/CACHE/HIDDEN/USERDATA start/count differ")


if __name__ == "__main__":
    main()
