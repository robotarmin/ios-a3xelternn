#!/usr/bin/env python3
"""
a3xelte-unpack-bootimg.py - unpack and document a Samsung Exynos7580 BOOT image.

Read-only: this tool never talks to a device. It takes a file
(a raw BOOT partition dump, a boot.img, or a firmware .tar/.tar.md5 that
contains boot.img or boot.img.lz4), splits it into its parts and writes a
report (report.md + report.json) that documents the exact format.

Format reference (citations: dev/a3xelte-bootimg.md in git history):
  * Android boot header v0, Samsung variant: the word at offset 40 is
    dt_size (AOSP later reused it as header_version).
  * Layout: header page | kernel | ramdisk | second | dt.img, each page-aligned.
  * dt.img is a Samsung "DTBH" table of DTBs.
  * Samsung builds append the 16-byte string "SEANDROIDENFORCE".

Usage:
  tools/a3xelte-unpack-bootimg.py <boot.img|BOOT.img|AP_*.tar.md5> [-o OUTDIR]

Python 3.8+, standard library only. If 'dtc' is on PATH each DTB is also
decompiled to .dts. If 'lz4' is on PATH, boot.img.lz4 inside a tar is handled.
"""

import argparse
import gzip
import hashlib
import io
import json
import lzma
import os
import shutil
import struct
import subprocess
import sys
import tarfile

BOOT_MAGIC = b"ANDROID!"
SEANDROID = b"SEANDROIDENFORCE"
DTBH_MAGIC = b"DTBH"
FDT_MAGIC = 0xD00DFEED
ARM64_MAGIC = b"ARM\x64"


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def pad(n, page):
    return (n + page - 1) // page * page


# ---------------------------------------------------------------- input ---

def load_input(path, outdir):
    """Return (bytes, description). Accepts raw image or Odin tar."""
    with open(path, "rb") as f:
        head = f.read(8)
    if head == BOOT_MAGIC:
        with open(path, "rb") as f:
            return f.read(), "raw boot image"
    # Odin .tar.md5 is a ustar archive with an md5 line appended; tarfile
    # stops at the end-of-archive marker, so the trailer is harmless.
    try:
        with tarfile.open(path, "r:") as tf:
            names = tf.getnames()
            for want in ("boot.img", "boot.img.lz4"):
                if want in names:
                    data = tf.extractfile(want).read()
                    if want.endswith(".lz4"):
                        data = lz4_decompress(data, outdir)
                    return data, "extracted %s from tar (%s)" % (want, os.path.basename(path))
            raise SystemExit("tar has no boot.img / boot.img.lz4; members: %s" % names[:20])
    except tarfile.ReadError:
        pass
    raise SystemExit("not a boot image (no ANDROID! magic) and not a tar: %s" % path)


def lz4_decompress(data, outdir):
    lz4 = shutil.which("lz4")
    if not lz4:
        raise SystemExit("boot.img.lz4 found but 'lz4' is not installed (pacman -S lz4)")
    tmp_in = os.path.join(outdir, "boot.img.lz4")
    tmp_out = os.path.join(outdir, "boot.img.from_lz4")
    with open(tmp_in, "wb") as f:
        f.write(data)
    subprocess.run([lz4, "-d", "-f", tmp_in, tmp_out], check=True,
                   stdout=subprocess.DEVNULL)
    with open(tmp_out, "rb") as f:
        return f.read()


# --------------------------------------------------------------- header ---

HDR_FMT = "<8s10I16s512s32s"   # up to and including id[8]
HDR_FIELDS = ["magic", "kernel_size", "kernel_addr", "ramdisk_size",
              "ramdisk_addr", "second_size", "second_addr", "tags_addr",
              "page_size", "word40_dt_size", "word44_unused", "name",
              "cmdline", "id"]


def parse_header(img):
    raw = struct.unpack_from(HDR_FMT, img, 0)
    h = dict(zip(HDR_FIELDS, raw))
    h["name"] = h["name"].split(b"\0", 1)[0].decode("latin-1")
    h["cmdline"] = h["cmdline"].split(b"\0", 1)[0].decode("latin-1")
    h["id_hex"] = h.pop("id").hex()
    # AOSP v0 has extra_cmdline[1024] at 608; Samsung's bootimg.h does not.
    extra = img[608:608 + 1024].split(b"\0", 1)[0]
    h["extra_cmdline_at_608"] = extra.decode("latin-1") if extra else ""
    h.pop("magic")
    return h


def check_id(img, h, parts):
    """mkbootimg puts SHA1(kernel,len,ramdisk,len,second,len[,dt,len]) in id."""
    results = {}
    for label, use_dt in (("aosp_v0(no dt)", False), ("samsung/cm(with dt)", True)):
        s = hashlib.sha1()
        for key in ("kernel", "ramdisk", "second") + (("dt",) if use_dt else ()):
            data = parts.get(key, b"")
            s.update(data)
            s.update(struct.pack("<I", len(data)))
        results[label] = s.digest().hex() == h["id_hex"][:40]
    return results


# --------------------------------------------------------------- kernel ---

def describe_kernel(k, outdir):
    d = {"size": len(k), "sha256": sha256(k)}
    body = k
    if k[:2] == b"\x1f\x8b":
        d["compression"] = "gzip"
        body = gzip.decompress(k)
        with open(os.path.join(outdir, "kernel.decompressed"), "wb") as f:
            f.write(body)
        d["decompressed_size"] = len(body)
    else:
        d["compression"] = "none"
    if len(body) >= 64 and body[56:60] == ARM64_MAGIC:
        code0, code1, text_offset, image_size, flags = struct.unpack_from("<IIQQQ", body, 0)
        d["arm64_image_header"] = {
            "code0": "0x%08x" % code0,
            "text_offset": "0x%x" % text_offset,
            "image_size": "0x%x" % image_size,
            "flags": "0x%x" % flags,
            "note": "image_size==0 means a pre-3.17 header: loader must use text_offset only",
        }
    else:
        d["arm64_image_header"] = None
    i = body.find(b"Linux version ")
    if i >= 0:
        d["linux_version"] = body[i:body.find(b"\n", i)].decode("latin-1", "replace")[:200]
    return d


# -------------------------------------------------------------- ramdisk ---

def describe_ramdisk(r):
    d = {"size": len(r), "sha256": sha256(r)}
    body = None
    if r[:2] == b"\x1f\x8b":
        d["compression"] = "gzip"
        body = gzip.decompress(r)
    elif r[:6] == b"\xfd7zXZ\x00":
        d["compression"] = "xz"
        body = lzma.decompress(r)
    elif r[:4] == b"\x02\x21\x4c\x18":
        d["compression"] = "lz4-legacy (not decoded here)"
    elif r[:6] in (b"070701", b"070702"):
        d["compression"] = "none"
        body = r
    else:
        d["compression"] = "unknown magic %s" % r[:8].hex()
    if body is not None:
        names = cpio_names(body)
        d["cpio_entries"] = len(names)
        d["cpio_sample"] = names[:40]
    return d


def cpio_names(b):
    names, off = [], 0
    while off + 110 <= len(b) and b[off:off + 5] == b"07070":
        namesize = int(b[off + 94:off + 102], 16)
        filesize = int(b[off + 54:off + 62], 16)
        name = b[off + 110:off + 110 + namesize - 1].decode("latin-1")
        if name == "TRAILER!!!":
            break
        names.append(name)
        off = pad(off + 110 + namesize, 4)
        off = pad(off + filesize, 4)
    return names


# ------------------------------------------------------------- DTBH/FDT ---

def parse_dtbh(dt, outdir):
    d = {"size": len(dt), "sha256": sha256(dt)}
    if dt[:4] != DTBH_MAGIC:
        d["format"] = "not DTBH (magic %s)" % dt[:4].hex()
        if len(dt) >= 4 and struct.unpack(">I", dt[:4])[0] == FDT_MAGIC:
            d["format"] = "single raw FDT"
            d["dtbs"] = [describe_fdt(dt, 0, outdir)]
        return d
    version, count = struct.unpack_from("<II", dt, 4)
    d["format"] = "Samsung DTBH"
    d["version"] = version
    d["count"] = count
    entries = []
    for i in range(count):
        chip, plat, sub, rev, rev_end, off, size, space = struct.unpack_from("<8I", dt, 12 + 32 * i)
        e = {"index": i, "chip": chip, "platform": "0x%x" % plat,
             "subtype": "0x%x" % sub, "hw_rev": rev, "hw_rev_end": rev_end,
             "offset": "0x%x" % off, "size": size, "space": "0x%x" % space}
        blob = dt[off:off + size]
        e.update(describe_fdt(blob, i, outdir))
        entries.append(e)
    d["dtbs"] = entries
    return d


def describe_fdt(blob, idx, outdir):
    e = {}
    if len(blob) < 40 or struct.unpack_from(">I", blob, 0)[0] != FDT_MAGIC:
        e["fdt"] = "bad magic"
        return e
    total = struct.unpack_from(">I", blob, 4)[0]
    blob = blob[:total]
    fn = os.path.join(outdir, "dtb_%02d.dtb" % idx)
    with open(fn, "wb") as f:
        f.write(blob)
    e["file"] = os.path.basename(fn)
    e["fdt_totalsize"] = total
    e["sha256"] = sha256(blob)
    try:
        props = fdt_root_props(blob)
        for k in ("model", "compatible", "model_info-chip", "model_info-platform",
                  "model_info-subtype", "model_info-hw_rev", "model_info-hw_rev_end"):
            if k in props:
                e[k] = props[k]
        e["chosen_bootargs"] = props.get("/chosen/bootargs")
        e["memory_reg"] = props.get("/memory/reg")
    except Exception as ex:  # report, don't die
        e["fdt_parse_error"] = repr(ex)
    dtc = shutil.which("dtc")
    if dtc:
        r = subprocess.run([dtc, "-I", "dtb", "-O", "dts", "-o", fn[:-4] + ".dts", fn],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        e["dts"] = os.path.basename(fn[:-4] + ".dts") if r.returncode == 0 else "dtc failed"
    return e


def fdt_root_props(b):
    """Minimal FDT walker: root props, /chosen/bootargs, /memory*/reg."""
    off_struct, off_strings = struct.unpack_from(">II", b, 8)
    out, path, p = {}, [], off_struct
    while True:
        tok = struct.unpack_from(">I", b, p)[0]
        p += 4
        if tok == 1:                                  # BEGIN_NODE
            end = b.index(b"\0", p)
            path.append(b[p:end].decode("latin-1"))
            p = pad(end + 1, 4)
        elif tok == 2:                                # END_NODE
            path.pop()
        elif tok == 3:                                # PROP
            ln, nameoff = struct.unpack_from(">II", b, p)
            p += 8
            val = b[p:p + ln]
            p = pad(p + ln, 4)
            name = b[off_strings + nameoff:b.index(b"\0", off_strings + nameoff)].decode()
            depth_path = "/".join(path[1:])
            if depth_path == "":
                out[name] = decode_prop(val)
            elif depth_path == "chosen" and name == "bootargs":
                out["/chosen/bootargs"] = decode_prop(val)
            elif depth_path.startswith("memory") and name == "reg":
                out["/memory/reg"] = ["0x%x" % x for x in struct.unpack(">%dI" % (ln // 4), val)]
        elif tok == 4:                                # NOP
            continue
        elif tok == 9:                                # END
            break
        else:
            raise ValueError("bad FDT token %d at 0x%x" % (tok, p - 4))
    return out


def decode_prop(v):
    if v and v[-1:] == b"\0" and all(32 <= c < 127 or c == 0 for c in v[:-1]):
        parts = [s.decode() for s in v[:-1].split(b"\0")]
        return parts[0] if len(parts) == 1 else parts
    if len(v) % 4 == 0 and v:
        vals = struct.unpack(">%dI" % (len(v) // 4), v)
        return vals[0] if len(vals) == 1 else list(vals)
    return v.hex()


# ----------------------------------------------------------------- main ---

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("image")
    ap.add_argument("-o", "--outdir", default=None)
    a = ap.parse_args()

    outdir = a.outdir or (os.path.splitext(os.path.basename(a.image))[0] + "_unpacked")
    os.makedirs(outdir, exist_ok=True)
    img, source = load_input(a.image, outdir)
    if img[:8] != BOOT_MAGIC:
        raise SystemExit("no ANDROID! magic")

    h = parse_header(img)
    page = h["page_size"]
    if page not in (2048, 4096, 16384):
        raise SystemExit("implausible page_size %d" % page)

    # Disambiguate word at offset 40: Samsung dt_size vs AOSP header_version.
    w40 = h["word40_dt_size"]
    w40_meaning = "dt_size" if w40 > 4 else "ambiguous (could be AOSP header_version %d)" % w40

    offs, parts, cur = {}, {}, page
    for key, size in (("kernel", h["kernel_size"]), ("ramdisk", h["ramdisk_size"]),
                      ("second", h["second_size"]),
                      ("dt", w40 if w40 > 4 else 0)):
        offs[key] = cur
        parts[key] = img[cur:cur + size]
        if len(parts[key]) != size:
            raise SystemExit("%s truncated: want %d bytes at 0x%x" % (key, size, cur))
        cur += pad(size, page)
    payload_end = cur

    for key, data in parts.items():
        if data:
            with open(os.path.join(outdir, key + (".img" if key == "dt" else "")), "wb") as f:
                f.write(data)

    # What follows the last page-aligned section?
    tail = img[payload_end:]
    nz = len(tail.rstrip(b"\0"))
    trailer = {"bytes_after_payload_total": len(tail),
               "nonzero_bytes_after_payload": nz,
               "starts_with_SEANDROIDENFORCE": tail[:16] == SEANDROID,
               "first_64_bytes_hex": tail[:64].hex()}
    if nz > 16:
        with open(os.path.join(outdir, "trailer.bin"), "wb") as f:
            f.write(tail[:nz])
        trailer["note"] = "extra signed/unknown data after payload saved to trailer.bin"

    report = {
        "input": os.path.abspath(a.image),
        "source": source,
        "image_size": len(img),
        "image_sha256": sha256(img),
        "header": h,
        "word40_interpretation": w40_meaning,
        "section_offsets": {k: "0x%x" % v for k, v in offs.items()},
        "payload_end": "0x%x" % payload_end,
        "id_sha1_matches": check_id(img, h, parts),
        "kernel": describe_kernel(parts["kernel"], outdir),
        "ramdisk": describe_ramdisk(parts["ramdisk"]) if parts["ramdisk"] else None,
        "second": {"size": len(parts["second"])} if parts["second"] else None,
        "dt": parse_dtbh(parts["dt"], outdir) if parts["dt"] else None,
        "trailer": trailer,
        "fits_in_BOOT_partition_33554432": payload_end + (16 if trailer["starts_with_SEANDROIDENFORCE"] else 0) <= 33554432,
    }
    with open(os.path.join(outdir, "report.json"), "w") as f:
        json.dump(report, f, indent=2)
    with open(os.path.join(outdir, "report.md"), "w") as f:
        f.write(render_md(report))
    sys.stdout.write(render_md(report))
    print("\nWrote %s/report.md, report.json and extracted parts." % outdir)


def render_md(r):
    h = r["header"]
    L = ["# BOOT image report", "",
         "- input: `%s` (%s)" % (r["input"], r["source"]),
         "- size: %d bytes, sha256 `%s`" % (r["image_size"], r["image_sha256"]), "",
         "## Header (boot_img_hdr v0, Samsung)", "", "| field | value |", "|---|---|"]
    for k in ("kernel_size", "kernel_addr", "ramdisk_size", "ramdisk_addr", "second_size",
              "second_addr", "tags_addr", "page_size", "word40_dt_size", "word44_unused"):
        v = h[k]
        L.append("| %s | %d (0x%x) |" % (k, v, v))
    L += ["| name | `%s` |" % h["name"], "| cmdline | `%s` |" % h["cmdline"],
          "| extra_cmdline@608 | `%s` |" % h["extra_cmdline_at_608"],
          "| id | `%s` |" % h["id_hex"], "",
          "- word at offset 40 interpreted as: %s" % r["word40_interpretation"],
          "- section offsets: %s; payload ends at %s" % (r["section_offsets"], r["payload_end"]),
          "- id SHA1 check: %s" % r["id_sha1_matches"], "",
          "## Kernel", "", "```", json.dumps(r["kernel"], indent=2), "```", "",
          "## Ramdisk", "", "```", json.dumps(r["ramdisk"], indent=2), "```", "",
          "## Second", "", "```", json.dumps(r["second"], indent=2), "```", "",
          "## dt.img", "", "```", json.dumps(r["dt"], indent=2), "```", "",
          "## Trailer", "", "```", json.dumps(r["trailer"], indent=2), "```", "",
          "- fits in 32 MiB BOOT partition: %s" % r["fits_in_BOOT_partition_33554432"], ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
