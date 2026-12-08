# BOOT image report

- input: `stock/boot-current.img` (raw boot image)
- size: 33554432 bytes, sha256 `54155e20d7219d074b933d7762e73b681cb6705a0d3bd361606486b1f6022371`

## Header (boot_img_hdr v0, Samsung)

| field | value |
|---|---|
| kernel_size | 16059464 (0xf50c48) |
| kernel_addr | 268468224 (0x10008000) |
| ramdisk_size | 2927024 (0x2ca9b0) |
| ramdisk_addr | 285212672 (0x11000000) |
| second_size | 0 (0x0) |
| second_addr | 284164096 (0x10f00000) |
| tags_addr | 268435712 (0x10000100) |
| page_size | 2048 (0x800) |
| word40_dt_size | 303104 (0x4a000) |
| word44_unused | 234881318 (0xe000126) |
| name | `SRPOJ08A001KU` |
| cmdline | `` |
| extra_cmdline@608 | `` |
| id | `4df676580c91164fc39202d5958e4a2f0d5fe5f7000000000000000000000000` |

- word at offset 40 interpreted as: dt_size
- section offsets: {'kernel': '0x800', 'ramdisk': '0xf51800', 'second': '0x121c800', 'dt': '0x121c800'}; payload ends at 0x1266800
- id SHA1 check: {'aosp_v0(no dt)': False, 'samsung/cm(with dt)': True}

## Kernel

```
{
  "size": 16059464,
  "sha256": "3831d685096478f408a9dfa85ba0e1051be4751ebe31fb46af3d8c4d02f879e1",
  "compression": "none",
  "arm64_image_header": {
    "code0": "0x14000010",
    "text_offset": "0x205000",
    "image_size": "0x0",
    "flags": "0x0",
    "note": "image_size==0 means a pre-3.17 header: loader must use text_offset only"
  },
  "linux_version": "Linux version 3.10.61-13952378 (dpi@SWDH7914) (gcc version 4.9 20150123 (prerelease) (GCC) ) #1 SMP PREEMPT Thu Oct 15 19:44:19 KST 2020"
}
```

## Ramdisk

```
{
  "size": 2927024,
  "sha256": "ef0947345c48e883fb06b7979b7adf5f98e6c6022335436920d67e0255bf09d8",
  "compression": "gzip",
  "cpio_entries": 62,
  "cpio_sample": [
    "acct",
    "bugreports",
    "cache",
    "config",
    "d",
    "data",
    "default.prop",
    "dev",
    "etc",
    "file_contexts.bin",
    "fstab.goldfish",
    "fstab.ranchu",
    "fstab.samsungexynos7580",
    "init",
    "init.baseband.rc",
    "init.container.rc",
    "init.environ.rc",
    "init.goldfish.rc",
    "init.ranchu.rc",
    "init.rc",
    "init.rilchip.rc",
    "init.rilepdg.rc",
    "init.samsungexynos7580.rc",
    "init.samsungexynos7580.usb.rc",
    "init.usb.configfs.rc",
    "init.usb.rc",
    "init.wifi.rc",
    "init.zygote32.rc",
    "lib",
    "lib/modules",
    "mnt",
    "oem",
    "oem/secure_storage",
    "oem/secure_storage/ss_config",
    "postrecovery.do",
    "proc",
    "property_contexts",
    "publiccert.pem",
    "sbin",
    "sbin/adbd"
  ]
}
```

## Second

```
null
```

## dt.img

```
{
  "size": 303104,
  "sha256": "b55e81ac4905ad7b4e0cd03e04b7a773c7f6feb42157134205113adf68e31491",
  "format": "Samsung DTBH",
  "version": 2,
  "count": 3,
  "dtbs": [
    {
      "index": 0,
      "chip": 7580,
      "platform": "0x50a6",
      "subtype": "0x217584da",
      "hw_rev": 0,
      "hw_rev_end": 0,
      "offset": "0x800",
      "size": 100352,
      "space": "0x20",
      "file": "dtb_00.dtb",
      "fdt_totalsize": 98838,
      "sha256": "7d0d34521c089b2cef3f26a7e972304824bb96fab936c903331ae6bdd78b8706",
      "model": "Samsung A3XE revision 00 board based on EXYNOS7580",
      "compatible": [
        "samsung,exynos7580-universal7580,r01",
        "samsung,exynos7580"
      ],
      "model_info-chip": 7580,
      "model_info-platform": "android",
      "model_info-subtype": "samsung",
      "model_info-hw_rev": [
        "",
        "",
        "",
        ""
      ],
      "model_info-hw_rev_end": [
        "",
        "",
        "",
        ""
      ],
      "chosen_bootargs": "console=ttySAC1,115200n8 ess_setup=0x46000000 pmic_info=0x02",
      "memory_reg": [
        "0x0",
        "0x40000000",
        "0x0",
        "0x60000000"
      ]
    },
    {
      "index": 1,
      "chip": 7580,
      "platform": "0x50a6",
      "subtype": "0x217584da",
      "hw_rev": 1,
      "hw_rev_end": 1,
      "offset": "0x19000",
      "size": 100352,
      "space": "0x20",
      "file": "dtb_01.dtb",
      "fdt_totalsize": 99111,
      "sha256": "2009c8d671aa45a93dfa8a8b568bbab0532af9d2ae1b336c9a67be7d586c0b06",
      "model": "Samsung A3XE revision 1 board based on EXYNOS7580",
      "compatible": [
        "samsung,exynos7580-universal7580,r01",
        "samsung,exynos7580"
      ],
      "model_info-chip": 7580,
      "model_info-platform": "android",
      "model_info-subtype": "samsung",
      "model_info-hw_rev": 1,
      "model_info-hw_rev_end": 1,
      "chosen_bootargs": "console=ttySAC1,115200n8 ess_setup=0x46000000 pmic_info=0x02",
      "memory_reg": [
        "0x0",
        "0x40000000",
        "0x0",
        "0x60000000"
      ]
    },
    {
      "index": 2,
      "chip": 7580,
      "platform": "0x50a6",
      "subtype": "0x217584da",
      "hw_rev": 2,
      "hw_rev_end": 7,
      "offset": "0x31800",
      "size": 100352,
      "space": "0x20",
      "file": "dtb_02.dtb",
      "fdt_totalsize": 99072,
      "sha256": "9c4cd1870b165dd9d70fef6cd05bbb6ab9ee83d4c6bb17c1be5aad80be88d721",
      "model": "Samsung A3XE revision 2 board based on EXYNOS7580",
      "compatible": [
        "samsung,exynos7580-universal7580,r01",
        "samsung,exynos7580"
      ],
      "model_info-chip": 7580,
      "model_info-platform": "android",
      "model_info-subtype": "samsung",
      "model_info-hw_rev": 2,
      "model_info-hw_rev_end": 7,
      "chosen_bootargs": "console=ttySAC1,115200n8 ess_setup=0x46000000 pmic_info=0x02",
      "memory_reg": [
        "0x0",
        "0x40000000",
        "0x0",
        "0x60000000"
      ]
    }
  ]
}
```

## Trailer

```
{
  "bytes_after_payload_total": 14260224,
  "nonzero_bytes_after_payload": 288,
  "starts_with_SEANDROIDENFORCE": true,
  "first_64_bytes_hex": "5345414e44524f4944454e464f524345050000000000000000000000000000002fc042a18a204c8decbb9ecc9ecbb4be9ff7009ce1e24c74d14436dbd77b7fe4",
  "note": "extra signed/unknown data after payload saved to trailer.bin"
}
```

- fits in 32 MiB BOOT partition: True
