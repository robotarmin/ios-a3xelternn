#!/usr/bin/env python3
"""a3xelte-scrub-ids.py [--offline] DIR - replace this phone's identifiers in every file
under DIR (text, binary and .tar members) with X's of the same length, so binary
layouts survive. Identifiers are never printed.

Identifier sources:
  * live over adb (default): serial numbers, adb serial, eMMC CID, panel
    cell_id/manufacture_code, cmdline tokens cordon/connie/sysscope/serialno;
  * --offline (phone not connected): the 64-bit board serial stored in
    /chosen/serial of any device-tree tar under DIR.

Passes, in order:
  1. exact field rules (ATAG_SERIAL, eMMC_SERIAL_NUMBER, LOT_ID);
  2. fuzzy field rules: ram-recovered logs (last_kmsg) contain bit-flipped copies
     such as "eMMC_SERIIL_NULBER" or "LOU_ID". Keys are matched with a small
     Hamming distance and the value after them is masked;
  3. known identifier values, exactly and with up to 2 flipped characters, in
     text, as raw 64-bit binary (both byte orders) and as two 32-bit words;
  4. device-tree tar member chosen/serial is masked whole.
"""
import io, os, re, subprocess, sys, tarfile

def sh(c):
    return subprocess.run(["adb", "shell", c], capture_output=True, text=True).stdout.replace("\r", "").strip()

def adb_identifiers():
    ids = set()
    for p in ("ro.serialno", "ro.boot.serialno", "ril.serialnumber", "ro.boot.ap_serial", "ro.boot.em.did"):
        ids.add(sh("getprop " + p))
    ids.add(subprocess.run(["adb", "get-serialno"], capture_output=True, text=True).stdout.strip())
    for f in ("/sys/class/mmc_host/mmc0/mmc0:0001/cid", "/sys/class/mmc_host/mmc0/mmc0:0001/serial",
              "/sys/class/lcd/panel/cell_id", "/sys/class/lcd/panel/manufacture_code"):
        ids.add(sh("cat %s 2>/dev/null" % f))
    cmd = sh("cat /proc/cmdline")
    for k in ("cordon", "connie", "androidboot.serialno", "sysscope"):
        m = re.search(r"\b" + re.escape(k) + r"=(\S+)", cmd)
        if m:
            ids.add(m.group(1))
    return ids

DT_SERIAL = ("chosen/serial", "./chosen/serial")

def dt_identifiers(d):
    ids = set()
    for root, _, files in os.walk(d):
        for fn in files:
            if not fn.endswith(".tar"):
                continue
            with tarfile.open(os.path.join(root, fn)) as t:
                for name in DT_SERIAL:
                    try:
                        v = t.extractfile(name).read()
                    except KeyError:
                        continue
                    if len(v) == 8 and v != b"X" * 8 and v != b"\0" * 8:
                        ids.add(v.hex())
    return ids

def expand(ids):
    ids = {i for i in ids if len(i) >= 6 and i != "REDACTED" and set(i) != {"X"}}
    words = set()
    # S-Boot prints 64-bit IDs as two 32-bit words: "ATAG_SERIAL: ... 0123abcd 4567ef89"
    for i in [i for i in ids if len(i) == 16]:
        words |= {i[:8], i[8:]}
        ids.add(i[:8] + " " + i[8:])
    ids |= words
    ids |= {i.lower() for i in ids} | {i.upper() for i in ids}
    text = sorted((i.encode() for i in ids), key=len, reverse=True)
    binary = []
    for i in ids:
        if len(i) == 16 and re.fullmatch(r"[0-9a-fA-F]{16}", i):
            b = bytes.fromhex(i)
            binary += [b, b[::-1], b[4:] + b[:4], b[:4][::-1] + b[4:][::-1]]
    return text, sorted(set(binary))

GENERIC = [  # identifier fields whose value we may not know in advance
    re.compile(rb"(ATAG_SERIAL: \S+ \S+ )[0-9A-Fa-f]+ [0-9A-Fa-f]+"),
    re.compile(rb"(eMMC_SERIAL_NUMBER:\{\{)[^}]*"),
    re.compile(rb"(LOT_ID )\S+"),
    # S-Boot's per-boot cordon/connie hashes (a new value every boot, 2026-12-08: 67
    # values in ~30 boots); masked anyway so every capture looks the same.
    re.compile(rb"(cordon=)[0-9a-f]{32}"),
    re.compile(rb"(connie=[A-Z0-9-]+_[A-Z]+_[A-Z]+_)[0-9a-f]{32}"),
]

# fuzzy keys: (key, max flipped chars, leading value tokens to keep, mask whole rest of line?)
FUZZY = [
    (b"SERIAL_NUMBER", 2, 0, True),
    (b"ATAG_SERIAL", 2, 2, True),
    (b"LOT_ID", 1, 0, False),
    (b"SerialNumber", 2, 0, False),
    (b"serialno", 1, 0, False),
]
SEP = b"{}:=-' \t\0"

def near(data, needle, k):
    """Start offsets where needle occurs with <= k differing bytes (pigeonhole on k+1 pieces)."""
    n = len(needle); step = -(-n // (k + 1)); hits = set()
    for off in range(0, n, step):
        piece = needle[off:off + step]; p = data.find(piece)
        while p != -1:
            s = p - off
            if 0 <= s and s + n <= len(data) and s not in hits:
                if sum(a != b for a, b in zip(data[s:s + n], needle)) <= k:
                    hits.add(s)
            p = data.find(piece, p + 1)
    return sorted(hits)

def mask(buf, a, b):
    for j in range(a, b):
        if buf[j] not in SEP and buf[j] != 0x0A:
            buf[j] = 0x58

def fuzzy_fields(buf):
    data = bytes(buf)
    for key, k, keep, rest in FUZZY:
        for s in near(data, key, k):
            j = s + len(key); eol = data.find(b"\n", j)
            eol = len(data) if eol == -1 else eol
            for _ in range(keep):  # skip kept tokens
                while j < eol and data[j] in SEP: j += 1
                while j < eol and data[j] not in SEP: j += 1
            while j < eol and data[j] in SEP: j += 1
            if rest:
                mask(buf, j, eol)
            else:
                e = j
                while e < eol and data[e] not in b" \t\0'\n": e += 1
                mask(buf, j, e)

def scrub(b, text, binary):
    orig = b
    for rx in GENERIC:
        b = rx.sub(lambda m: m.group(1) + b"X" * (len(m.group(0)) - len(m.group(1))), b)
    for p in text:
        b = b.replace(p, b"X" * len(p))
    for p in binary:
        b = b.replace(p, b"X" * len(p))
    buf = bytearray(b)
    fuzzy_fields(buf)
    data = bytes(buf)
    for p in text:  # bit-flipped copies of known values
        if len(p) >= 8 and b" " not in p:
            for s in near(data, p, 2 if len(p) >= 12 else 1):
                buf[s:s + len(p)] = b"X" * len(p)
    b = bytes(buf)
    return b, sum(x != y for x, y in zip(orig, b))

def main(argv):
    offline = "--offline" in argv
    dirs = [a for a in argv if not a.startswith("--")]
    if len(dirs) != 1:
        sys.exit(__doc__)
    d = dirs[0]
    ids = dt_identifiers(d) | (set() if offline else adb_identifiers())
    text, binary = expand(ids)
    if not text:
        sys.exit("no identifiers read - is adb connected (or use --offline with a device-tree tar)? "
                 "Refusing to claim the logs are clean.")
    total = 0
    for root, _, files in os.walk(d):
        for fn in files:
            path = os.path.join(root, fn)
            if fn.endswith(".tar"):
                src = tarfile.open(path); out = io.BytesIO(); dst = tarfile.open(fileobj=out, mode="w")
                for m in src.getmembers():
                    if m.isfile():
                        data = src.extractfile(m).read()
                        if m.name in DT_SERIAL:
                            new, n = b"X" * len(data), sum(c != 0x58 for c in data)
                        else:
                            new, n = scrub(data, text, binary)
                        total += n
                        m.size = len(new); dst.addfile(m, io.BytesIO(new))
                    else:
                        dst.addfile(m)
                dst.close(); src.close()
                with open(path, "wb") as f: f.write(out.getvalue())
            else:
                with open(path, "rb") as f: b = f.read()
                nb, n = scrub(b, text, binary)
                if n:
                    total += n
                    with open(path, "wb") as f: f.write(nb)
    print("scrub_ids: %d identifier forms, %d bytes masked in %s%s"
          % (len(text) + len(binary), total, d, " (offline)" if offline else ""))

if __name__ == "__main__":
    main(sys.argv[1:])
