#!/usr/bin/env python3
"""Self-test for a3xelte-unpack-bootimg.py using a synthetic image built to the
documented format (header v0 + dt_size@40 + DTBH + SEANDROIDENFORCE).
This proves the parser matches our *reading of the source*, not that it
matches a real S-Boot image. Run: python3 tools/test-a3xelte-unpack-bootimg.py"""

import gzip, hashlib, json, os, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = 2048


def pad(b, n=PAGE):
    return b + b"\0" * (-len(b) % n)


def fdt(model, hw_rev):
    """Tiny valid FDT: / { model; model_info-*; chosen { bootargs }; memory { reg } }"""
    strings, st = b"", {}

    def sid(n):
        nonlocal strings
        if n not in st:
            st[n] = len(strings)
            strings += n.encode() + b"\0"
        return st[n]

    def prop(n, v):
        return struct.pack(">III", 3, len(v), sid(n)) + v + b"\0" * (-len(v) % 4)

    def node(n, body):
        nm = n.encode() + b"\0"
        return struct.pack(">I", 1) + nm + b"\0" * (-len(nm) % 4) + body + struct.pack(">I", 2)

    root = (prop("model", model.encode() + b"\0") +
            prop("model_info-chip", struct.pack(">I", 7580)) +
            prop("model_info-platform", b"android\0") +
            prop("model_info-subtype", b"samsung\0") +
            prop("model_info-hw_rev", struct.pack(">I", hw_rev)) +
            prop("model_info-hw_rev_end", struct.pack(">I", hw_rev)) +
            node("chosen", prop("bootargs", b"console=ttySAC1,115200n8\0")) +
            node("memory@40000000", prop("reg", struct.pack(">4I", 0, 0x40000000, 0, 0x60000000))))
    struct_blk = node("", root) + struct.pack(">I", 9)
    rsv = b"\0" * 16
    off_rsv = 40
    off_struct = off_rsv + len(rsv)
    off_strings = off_struct + len(struct_blk)
    total = off_strings + len(strings)
    hdr = struct.pack(">10I", 0xD00DFEED, total, off_struct, off_strings, off_rsv,
                      17, 16, 0, len(strings), len(struct_blk))
    return hdr + rsv + struct_blk + strings


def dtbh(blobs):
    n = len(blobs)
    hdr_sz = 12 + 32 * n + 4
    off = (hdr_sz + PAGE - 1) // PAGE * PAGE
    entries, body = b"", b""
    for rev, b in blobs:
        size = len(pad(b))
        entries += struct.pack("<8I", 7580, 0x50a6, 0x217584da, rev, rev, off, size, 0x20)
        body += pad(b)
        off += size
    head = b"DTBH" + struct.pack("<II", 2, n) + entries + b"\0" * 4
    return pad(head) + body


def main():
    kernel = bytearray(4096)
    struct.pack_into("<IIQQQ", kernel, 0, 0x14000000, 0, 0x205000, 0, 0)
    kernel[56:60] = b"ARM\x64"
    kernel += b"Linux version 3.10.61-synthetic (test)\n"
    kernel = bytes(kernel)
    cpio = (b"070701" + b"0" * 48 + b"%08X" % 0 + b"0" * 32 + b"%08X" % 5 + b"0" * 8 +
            b"init\0")
    cpio = cpio + b"\0" * (-len(cpio) % 4)
    tr = b"070701" + b"0" * 48 + b"%08X" % 0 + b"0" * 32 + b"%08X" % 11 + b"0" * 8 + b"TRAILER!!!\0"
    ramdisk = gzip.compress(cpio + tr)
    dt = dtbh([(0, fdt("Samsung A3XE revision 00 board", 0)),
               (2, fdt("Samsung A3XE revision 2 board", 2))])

    sha = hashlib.sha1()
    for d in (kernel, ramdisk, b"", dt):
        sha.update(d); sha.update(struct.pack("<I", len(d)))
    hdr = struct.pack("<8s10I16s512s32s", b"ANDROID!", len(kernel), 0x10008000,
                      len(ramdisk), 0x11000000, 0, 0x10f00000, 0x10000100, PAGE,
                      len(dt), 0, b"SRPOI17A000KU\0", b"", sha.digest())
    img = pad(hdr) + pad(kernel) + pad(ramdisk) + pad(dt) + b"SEANDROIDENFORCE" + b"\0" * 4096

    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "boot.img")
        open(p, "wb").write(img)
        out = os.path.join(td, "out")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "a3xelte-unpack-bootimg.py"), p, "-o", out],
                       check=True, stdout=subprocess.DEVNULL)
        r = json.load(open(os.path.join(out, "report.json")))
        checks = {
            "page_size": r["header"]["page_size"] == 2048,
            "dt_size": r["header"]["word40_dt_size"] == len(dt),
            "id_with_dt": r["id_sha1_matches"]["samsung/cm(with dt)"] is True,
            "text_offset": r["kernel"]["arm64_image_header"]["text_offset"] == "0x205000",
            "linux_version": "3.10.61" in r["kernel"]["linux_version"],
            "ramdisk_cpio": r["ramdisk"]["cpio_sample"] == ["init"],
            "dtbh_count": r["dt"]["count"] == 2,
            "dtb_model": r["dt"]["dtbs"][1]["model"] == "Samsung A3XE revision 2 board",
            "dtb_hw_rev": r["dt"]["dtbs"][1]["model_info-hw_rev"] == 2,
            "bootargs": r["dt"]["dtbs"][0]["chosen_bootargs"] == "console=ttySAC1,115200n8",
            "memory": r["dt"]["dtbs"][0]["memory_reg"] == ["0x0", "0x40000000", "0x0", "0x60000000"],
            "seandroid": r["trailer"]["starts_with_SEANDROIDENFORCE"] is True,
            "files": all(os.path.exists(os.path.join(out, f)) for f in
                         ("kernel", "ramdisk", "dt.img", "dtb_00.dtb", "dtb_01.dtb", "report.md")),
        }
    bad = [k for k, v in checks.items() if not v]
    for k, v in checks.items():
        print("%-14s %s" % (k, "ok" if v else "FAIL"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
