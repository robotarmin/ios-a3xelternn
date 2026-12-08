# BOOT image format (Samsung Exynos7580, a3xelte)

Source-derived description. Each row moves from **expected** to **confirmed**
only when `tools/a3xelte-unpack-bootimg.py` has been run on the real stock BOOT dump
and its report is in `hwlogs/m0-bootimg-report.md`. **Done 2026-12-08:** the BOOT partition held Samsung's
own image `SRPOJ08A001KU`, kernel `3.10.61-13952378` (Oct 2020), sha256 in `hwlogs/m0-boot-stock.sha256`.
Citations use the aliases defined in `docs/a3xelte-hardware.md`.

## Layout

```
offset 0            +---------------------------+
                    | boot_img_hdr (v0)         |  1 page (2048 B)
page_size           +---------------------------+
                    | kernel (arm64 Image or    |  ceil(kernel_size / 2048) pages
                    |  Image.gz)                |
                    +---------------------------+
                    | ramdisk (gzip cpio)       |  ceil(ramdisk_size / 2048) pages
                    +---------------------------+
                    | second (normally empty)   |  ceil(second_size / 2048) pages
                    +---------------------------+
                    | dt.img (Samsung DTBH)     |  ceil(dt_size / 2048) pages
                    +---------------------------+
                    | "SEANDROIDENFORCE"        |  16 bytes, not page-aligned
                    | rollback idx (u8=5) + 15×0|  stock only: matches EFUSE "RB count 5"
                    | RSA signature             |  256 bytes, stock only
                    +---------------------------+
                    | zero fill to 32 MiB       |  (partition dumps only)
```

## Header fields (little-endian u32 unless noted)

| off | field | expected value | source | confirmed |
|---|---|---|---|---|
| 0 | magic[8] | `ANDROID!` | `hwsamsung:dtbhtool/bootimg.h:23` | yes |
| 8 | kernel_size | – | `bootimg.h:32` | yes (0xf50c48) |
| 12 | kernel_addr | `0x10008000` | `common:BoardConfigCommon.mk:60-61` | yes |
| 16 | ramdisk_size | – | `bootimg.h:35` | yes |
| 20 | ramdisk_addr | `0x11000000` | `BoardConfigCommon.mk:60-61` | yes |
| 24 | second_size | 0 | `bootimg.h:38` | yes (0) |
| 28 | second_addr | `0x10f00000` (AOSP default base+0xf00000) | AOSP mkbootimg default | yes |
| 32 | tags_addr | `0x10000100` | `BoardConfigCommon.mk:60-61` | yes |
| 36 | page_size | 2048 | `BoardConfigCommon.mk:62` | yes |
| 40 | **dt_size** | size of dt.img (AOSP later reused this word as `header_version`) | `bootimg.h:43` | yes (0x4a000) |
| 44 | unused / **os_version** | stock: `0x0e000126` = Android 7.0.0, patch level 2018-06 (AOSP encoding) | `bootimg.h:44` says 0; stock image disagrees | yes |
| 48 | name[16] | build-specific | `bootimg.h:45` | yes (`SRPOJ08A001KU`) |
| 64 | cmdline[512] | probably empty; **S-Boot ignores it** | `BoardConfigCommon.mk:64` | yes (empty) |
| 576 | id[32] | SHA1 over kernel, ramdisk, second, dt (each followed by its u32 length) | Samsung/CM mkbootimg | yes, **with** dt |

## dt.img: Samsung DTBH

From `hwsamsung:dtbhtool/dtbtool.txt` and `common:include/samsung_dtbh.h:21-28`:

```
"DTBH" | u32 version = 2 | u32 count
count × { u32 chip(=7580), platform(=0x50a6), subtype(=0x217584da),
          hw_rev, hw_rev_end, offset, size, space(=0x20) }
u32 0 (end marker), pad to page
DTB blobs, each page-aligned; 'offset' is from the start of "DTBH"
```
S-Boot picks the entry whose `[hw_rev, hw_rev_end]` contains the board revision.
It then patches it (memory, cmdline and probably serial numbers) and passes its address in `x0`.

## Kernel entry (what our shim must expect)

| item | expected | status |
|---|---|---|
| Image header `text_offset` | `0x205000` | from source (`kernel:arch/arm64/Makefile:54`) |
| Physical load address | **`0x40205000`**. S-Boot loads the whole image at `0x40204800` (header page first), ignoring `kernel_addr` | **observed**: `hwlogs/m0-hwinfo-20261208-172904/sboot_log_excerpt.txt:221,300` |
| Gzip-compressed Image accepted? | **UNKNOWN**. We'll use an uncompressed Image | – |
| `x0` | DTB physical address, expected **`0x48000000`** (S-Boot copies the selected DTB there) | DTB address **observed** (`sboot_log_excerpt.txt:256,299`); register use from Linux protocol |
| Ramdisk | copied to **`0x42000000`** | **observed** (`sboot_log_excerpt.txt:298`) |
| Signature | Unsigned images get `Set invalid sign flag` and still boot (seen for RECOVERY) | **observed** (`sboot_log_excerpt.txt:221-228`) |
| DTB selection | DTBH entry whose `[hw_rev, hw_rev_end]` contains 2 (chip id `0x1d9c` = 7580) | **observed** (`sboot_log_excerpt.txt`, dtbh_header block) |
| MMU / D-cache | off | same |
| EL | 1 or 2 | **UNKNOWN**, shim prints `CurrentEL` |
| Other CPUs | parked in firmware (PSCI) | expected; shim parks MPIDR≠0 anyway |
| Ramdisk required? | Header rule says kernel and ramdisk are required (`bootimg.h:73`) | M1 always ships a small ramdisk |
| Max image size | partition is 33554432 bytes, but keep it **< ~29.9 MiB** so the one-piece load from `0x40204800` stays below the ramdisk target `0x42000000` (inferred) | `device:BoardConfig.mk:42`; a3xelte-hardware.md §11 |

Format cross-check: `tools/a3xelte-unpack-bootimg.py` on `twrp-3.7.0_9-0-a3xelte.img` (a real Samsung-format image) found a v0 header, page 2048, dt_size at offset 40, a 3-entry DTBH, `SEANDROIDENFORCE`, and an id SHA1 that includes dt. It is **not** the stock BOOT, so the header table above stays unconfirmed.

## Answers from the stock dump (`hwlogs/m0-bootimg-report.md`)

1. The kernel is an **uncompressed** arm64 Image with an old-style header (`text_offset 0x205000`, `image_size 0`). `name` = `SRPOJ08A001KU`.
2. After `SEANDROIDENFORCE` come 16 bytes (`05` + zeros: anti-rollback index 5) and a 256-byte signature. Custom images without either still pass the rollback check (`RB count: device(0x5), binary(0x5)`), get `Set invalid sign flag`, and reach `Starting kernel` (`hwlogs/m0-hwinfo-20261208-172904/last_kmsg.txt`, TWRP 3.7.0 and 3.2.3 boots).
3. dt.img holds 3 DTBs: rev 0, rev 1, rev 2–7. The `id` SHA1 **includes** dt.
4. Ramdisk: gzip cpio, 62 entries.
5. A 31.3 MiB image (TWRP 3.7.0) loaded from `0x40204800` still reached `Starting kernel`, so the ~29.9 MiB limit above is caution, not a known hard limit.
