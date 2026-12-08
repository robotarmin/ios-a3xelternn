#!/usr/bin/env python3
"""a3xelte-twrp-settings-on-cache.py TWRP_IMG OUT_IMG - rebuild TWRP 3.2.3 (a3xelte) so it
keeps its settings on CACHE and never touches USERDATA. Host only.

After the GPT resize USERDATA holds the iOS root (no ext4), so stock TWRP could not
save `.twrps` and asked "Keep System Read only?" on every boot. This edits only
etc/recovery.fstab inside the gzip'd newc cpio ramdisk:
  * /cache gets `storage;settingsstorage` (TWRP logs "Settings storage is '/cache'"),
  * the /data line (USERDATA) is removed, so Format Data / factory reset cannot reach it.
Every other cpio entry stays byte-identical (checked). Repacked with
tools/a3xelte-pack-probe.py using the image's own kernel and DTBH.
"""
import gzip
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def entries(d):
    o = 0
    while True:
        h = d[o:o + 110]
        if h[:6] != b"070701":
            sys.exit("ramdisk is not a newc cpio archive")
        f = [int(h[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
        ns, fs = f[11], f[6]
        name = d[o + 110:o + 110 + ns - 1].decode()
        p = (o + 110 + ns + 3) & ~3
        yield name, f, d[o + 110:o + 110 + ns], d[p:p + fs]
        if name == "TRAILER!!!":
            return
        o = (p + fs + 3) & ~3


def pad(b):
    return b + b"\0" * (-len(b) % 4)


def edit_fstab(text):
    out = []
    for line in text.split("\n"):
        if line.startswith("/data "):
            continue
        if line.startswith("/cache "):
            if not line.endswith('flags=display="Cache"'):
                sys.exit("unexpected /cache line: " + line)
            line += ";storage;settingsstorage"
        out.append(line)
    return "\n".join(out)


def main(src, dst):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        subprocess.run([sys.executable, str(ROOT / "tools/a3xelte-unpack-bootimg.py"), "-o", str(tmp / "u"), src],
                       check=True, capture_output=True)
        d = gzip.decompress((tmp / "u/ramdisk").read_bytes())
        out = b""
        for name, f, rawname, data in entries(d):
            if name == "etc/recovery.fstab":
                data = edit_fstab(data.decode()).encode()
                f[6] = len(data)
            hdr = b"070701" + b"".join(b"%08X" % x for x in f)
            out += pad(hdr + rawname) + (pad(data) if name != "TRAILER!!!" else b"")
        out += b"\0" * (-len(out) % 512)
        a = {n: x for n, _, _, x in entries(d)}
        b = {n: x for n, _, _, x in entries(out)}
        if a.keys() != b.keys() or [n for n in a if a[n] != b[n]] != ["etc/recovery.fstab"]:
            sys.exit("cpio check failed: more than etc/recovery.fstab changed")
        (tmp / "ramdisk.gz").write_bytes(gzip.compress(out, 9))
        subprocess.run([sys.executable, str(ROOT / "tools/a3xelte-pack-probe.py"), "--ramdisk",
                        str(tmp / "ramdisk.gz"), src, str(tmp / "u/kernel"), dst], check=True)
        print(b["etc/recovery.fstab"].decode())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
