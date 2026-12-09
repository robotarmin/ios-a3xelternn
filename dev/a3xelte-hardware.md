# Hardware facts: Samsung Galaxy A3 (2016), SM-A310F, `a3xelte`

Rules for this file:
- Every fact cites `repo:path:line` in the reference sources pinned below. Run
  `tools/a3xelte-fetch-refs.sh` to get the exact same checkouts under `ref/`.
- **UNKNOWN** means the source doesn't settle it. Each UNKNOWN says how to find out.
- "Source says" is not the same as "verified on hardware". Hardware verification
  is tracked in `dev/STATUS.md` and needs a log in `hwlogs/`.

## Pinned references

| alias | repository | branch | commit |
|---|---|---|---|
| `kernel` | LineageOS/android_kernel_samsung_universal7580 | lineage-18.1 | `2a746c1bc1a41eae05988c153f527c8a5dc72d07` |
| `device` | LineageOS/android_device_samsung_a3xelte | lineage-18.1 | `6a9c9cfad6e09127a07faba24916ee0de228263c` |
| `common` | LineageOS/android_device_samsung_universal7580-common | lineage-18.1 | `1a9704712d8c7f9938ada30da91e5287af1bfa8d` |
| `hwsamsung` | LineageOS/android_hardware_samsung | lineage-18.1 | `6710479da9e205360dc9097a7aa264bb40e6e5be` |

Shorthands used below:
- `DTS` = `kernel:arch/arm64/boot/dts/exynos7580-a3xelte_eur_open_02.dts`
- `QDTSI` = `kernel:arch/arm64/boot/dts/exynos7580-q.dtsi`
- `DEFCONFIG` = `kernel:arch/arm64/configs/lineageos_a3xelte_defconfig`
- `hw:` = `hwlogs/m0-hwinfo-20261208-172904/`. **Observed on the real phone** (TWRP 3.2.3-0, bootloader A310FXXS5CTJ2), not just read from source.
- `a1:` = `hwlogs/a1-probe-20261208-180437/probe_record.txt`; `a1h:` = `hwlogs/a1-hold-20261208-180836/`. Our A1 probe's own record on the phone.

## 0. Which device tree applies

| fact | value | source |
|---|---|---|
| DTBs built for this phone | `exynos7580-a3xelte_eur_open_{00,01,02}.dtb` | `kernel:arch/arm64/boot/dts/Makefile:8` |
| rev 02 DTB covers board revs | `hw_rev` 2 to `hw_rev_end` 7 | `DTS:24-25` |
| rev 00 / rev 01 DTBs | hw_rev 0 only / hw_rev 1 only | `..._eur_open_00.dts:24-25`, `..._eur_open_01.dts:24-25` |
| rev 02 includes | the **quad-core** SoC DTSI `exynos7580-q.dtsi`, not the 8-core `exynos7580.dtsi` | `DTS:14` |
| **My board revision** | **2** (rev 02 DTB applies, entry hw_rev 2–7) | `hw:dt_hwrev.txt`; `hw:proc_cmdline.txt` (`androidboot.hw_rev=2`); `hw:sboot_log_excerpt.txt:256` |

## 1. SoC and CPU

| fact | value | source |
|---|---|---|
| Kernel SoC config | `CONFIG_SOC_EXYNOS7580=y` | `DEFCONFIG:288` |
| CPU count in kernel config | `CONFIG_NR_CPUS=4` | `DEFCONFIG:335` |
| Cores in DT | 4× `arm,cortex-a53`, MPIDR `0x000`–`0x003` (cluster 0 only) | `QDTSI:96-145` |
| SMP bring-up | PSCI via `smc`; `cpu_on = 0xC4000003` (PSCI 0.1 IDs given explicitly) | `QDTSI:271-277` |
| CPU OPP table | 300 MHz to 1.6 GHz | `QDTSI:102-118` |
| "Exynos 7578" name | Not in the source. The source only says Exynos7580 plus a quad DTSI. Treat 7578 as a marketing name. | – |
| CPU clock left by S-Boot | `PLL_CPU = 806MHz` (S-Boot). Under TWRP's kernel cpufreq reported max 1.7 GHz, current 1.2 GHz. Rule 4: the shim keeps what S-Boot left. | `hw:sboot_log_excerpt.txt:139`; `hw:cpufreq.txt` |
| A53 revision (rNpM) | **r0p3** (implementer 0x41, part 0xd03, variant 0, revision 3); crypto extensions present (aes, pmull, sha1, sha2, crc32) | `hw:proc_cpuinfo.txt` |
| Exception level at kernel entry | **EL1**, MMU off (SCTLR_EL1 `0x30c5183e`), x0 = FDT `0x48000000`, x3 = `0x40205000`, VBAR_EL1 left at `0x43e00800` (S-Boot). Same as the A5. | a1: `CurrentEL`, `SCTLR`, `x0`, `VBAR` (A1 probe on hardware, 2026-12-08) |
| EL3 firmware | Present. 9 MiB reserved for "EL3 monitor, secure interpreter" | `kernel:arch/arm64/boot/dts/exynos7580-reserve-1500MB.dtsi:12` |

## 2. Memory

| fact | value | source |
|---|---|---|
| DRAM in DT | base `0x4000_0000`, size `0x6000_0000` (1.5 GiB) | `kernel:.../exynos7580-reserve-1500MB.dtsi:16-19` (included at `DTS:13`) |
| Reserved: EL3 monitor | `0x9F70_0000` + `0x90_0000` | `...reserve-1500MB.dtsi:12` |
| Reserved: modem (CP) | `0x9000_0000` + `0x5C0_0000` (92 MiB) | `...reserve-1500MB.dtsi:13` |
| Other carve-outs (ION, MFC, FD) | `0x9900_0000`–`0x9F70_0000` | `...reserve-1500MB.dtsi:26-73` |
| Exynos-snapshot debug area passed on cmdline | `ess_setup=0x46000000` | `DTS:29` |
| What S-Boot actually passes as RAM | 4 banks: `0x40000000`, `0x58000000`, `0x70000000` (each `0x18000000`) and `0x88000000` (`0x17700000`), so RAM is **`0x40000000`–`0x9F6FFFFF`, 1527 MiB**, ending where the EL3 area starts | `hw:sboot_log_excerpt.txt:279-282`; `hw:dt_memory_reg.txt`; `hw:proc_iomem.txt:55` |

**Rule for our code:** never touch `0x9000_0000`–`0xA000_0000`. Treat the modem and EL3 areas as hostile to overwrite, because the modem may still be running from S-Boot.

## 3. Interrupt controller

| fact | value | source |
|---|---|---|
| Type | `compatible = "arm,cortex-a15-gic"` = **GICv2** programming model | `QDTSI:260-261` |
| GICD (distributor) | `0x10C0_1000`, size `0x1000` | `QDTSI:264` |
| GICC (CPU interface) | `0x10C0_2000`, size `0x1000` | `QDTSI:265` |
| GICH (virt control) | `0x10C0_4000`, size `0x2000` | `QDTSI:266` |
| GICV (virt CPU iface) | `0x10C0_6000`, size `0x2000` | `QDTSI:267` |
| Kernel driver | `CONFIG_ARM_GIC=y` | `DEFCONFIG:3398` |
| Is it specifically a GIC-400? | **UNKNOWN.** The DT only says GICv2-compatible. **M1 shim reads `GICD_IIDR` (GICD+0x008)**; a GIC-400 reports `0x0200143B`. | – |

## 4. Timers

| fact | value | source |
|---|---|---|
| ARM generic timer | `arm,armv8-timer`, **26 MHz** (`clock-frequency` given in DT, so CNTFRQ may not be programmed by firmware) | `QDTSI:279-285` |
| Timer PPIs | sec-phys 13, non-sec-phys 14, virt 11, hyp 10 | `QDTSI:281-284` |
| Linux uses | `use-physical-timer` | `QDTSI:287` |
| Kernel config | `CONFIG_ARM_ARCH_TIMER=y` | `DEFCONFIG:3253` |
| Also present: Samsung MCT | `0x100B_0000`, SPIs 102–113 (Linux uses it as clockevent only) | `QDTSI:365-392` |
| Does firmware set `CNTFRQ_EL0`? | **No: reads 0** (as on the A5). The counter itself runs: CNTPCT advanced 2,600,000 ticks during the probe's sample loop. Its rate is taken from the DTS (26 MHz); the watchdog cross-check below is consistent with it. | a1: `CNTFRQ_EL0`, `CNTPCT delta` |

## 5. UART (debug console)

| fact | value | source |
|---|---|---|
| Console in stock DT | `console=ttySAC1,115200n8` → **UART1** | `DTS:29` |
| Kernel default cmdline | `console=/dev/ttySAC1` | `DEFCONFIG:402` |
| UART0 | `0x1380_0000`, SPI 421 | `QDTSI:420-428` |
| **UART1** | **`0x1381_0000`, SPI 422**, pins `gpb0-0`/`gpb0-1` func 2 | `QDTSI:431-440`; `kernel:arch/arm64/boot/dts/exynos7580-pinctrl.dtsi:678-682` |
| UART2 | `0x1382_0000`, SPI 423 | `QDTSI:442-451` |
| UART3 (audio block) | `0x1106_0000`, disabled | `QDTSI:453-465` |
| Register layout (Samsung UART) | ULCON 0x00, UCON 0x04, UFCON 0x08, UTRSTAT 0x10, UFSTAT 0x18, **UTXH 0x20**, URXH 0x24, UBRDIV 0x28, UFRACVAL (`S3C2443_DIVSLOT`) 0x2C | `kernel:include/linux/serial_s3c.h:32-41,174` |
| TX-empty bits | UTRSTAT bit2 TXE, bit1 TXFE; UFSTAT bit24 TX FIFO full (S5PV210+) | `serial_s3c.h:158-159,244` |
| Kernel driver | `CONFIG_SERIAL_SAMSUNG=y` | `DEFCONFIG:1604` |
| USB-connector UART mux | MUIC **SM5504** on GPIO-I2C (addr `0x14`). Its UART path select is `gpd2-2`, and `uart-ap` is set, so **gpd2-2 high = AP UART**, low = modem UART | `DTS:479-488`; `kernel:drivers/muic/universal/muic_dt.c:223,271-279` |
| Jig resistors MUIC knows | 619K "Jig UART On", 523K "Jig UART Off" (also 255K/301K USB jigs) | `DTS:504-509` |
| Is UART1 the one routed to the jig? | Moot: the owner has no jig. S-Boot also reports `rustproof mode Enabled` ("user build & not FAC"), which suggests UART on the USB connector is blocked on this retail phone anyway. | `hw:sboot_log_excerpt.txt:142-144,289` |
| Does S-Boot leave UART1 configured (baud, pins, mux)? | **UNKNOWN.** M1 assumes yes and only writes UTXH. M1 test confirms. | – |
| **Signal voltage on the micro-USB D+/D- pins** | **UNKNOWN; not in the DT.** Measure before connecting (see `dev/a3xelte-recovery.md` §5). | – |

## 6. Watchdog (needed for safety rule 5)

| fact | value | source |
|---|---|---|
| Watchdog for this phone (quad DTSI) | **`0x101C_0000`**, SPI 100, `pmu_wdt_reset_type = 0` | `QDTSI:729-737` |
| Conflict: the 8-core DTSI uses a different instance | `0x101B_0000` with `pmu_wdt_reset_type = 1` | `kernel:arch/arm64/boot/dts/exynos7580.dtsi:822-830` |
| Interpretation | two watchdogs, one per cluster. Type 0 maps to `CPU_WDTRESET` (bit 23) and type 1 to `APL_WDTRESET` (bit 24) | `kernel:arch/arm64/mach-exynos/pmu.c:174-191`; `kernel:arch/arm64/mach-exynos/include/mach/regs-pmu-exynos7580.h:1356-1357` |
| Registers | WTCON 0x00, WTDAT 0x04, WTCNT 0x08, WTCLRINT 0x0C; WTCON: RSTEN bit0, INTEN bit2, ENABLE bit5, DIV bits[4:3] (3=÷128), PRESCALE bits[15:8] | `kernel:drivers/watchdog/s3c2410_wdt.h:19-22,28-38` |
| PMU gating of the reset | To actually reset, clear the bit in `PMU+0x408` (AUTOMATIC_DISABLE_WDT) **and** in `PMU+0x40C` (MASK_WDT_RESET_REQUEST) | `kernel:arch/arm64/mach-exynos/pmu.c:198-209`; `regs-pmu-exynos7580.h:97-98` |
| Watchdog clock | `pclk_wdt` (clock id 1030), gate `CMU_PERI 0x139F0000 + 0x900` (EN_PCLK_PERIS) bit 1, parent `dout_aclk_peri_66`, flag `CLK_IGNORE_UNUSED` | `kernel:drivers/clk/samsung/clk-exynos7580.c:1252-1253`; `kernel:arch/arm64/mach-exynos/include/mach/regs-clock-exynos7580.h:32,394`; `kernel:drivers/clk/samsung/clk-exynos7580.c:67`; `QDTSI:733` |
| Watchdog input frequency | **≈66.5 MHz measured** relative to the arch counter (assumed 26 MHz): at ÷256 ÷128 the counter ran 2030 Hz, so count `0xFFFF` = **≈32.3 s**. Matches the `dout_aclk_peri_66` parent name. Same value on two runs. | a1 and `a1h:probe_record.txt` (`watchdog tick rate`) |
| Does S-Boot leave the watchdog running? | **Running but harmless:** at entry WTCON `0x8021` (enabled, reset bit set, prescaler 0x80, ÷16), WTDAT `0x8000`, while PMU `0x408` and `0x40C` are `0xffffffff`, so its reset request is masked. (Linux later reported "inactive", `hw:dmesg.txt:975`.) Our shim re-programs it and unmasks bit 23; that reset **works**. | a1: `WDT at entry`, `PMU 0x408 / 0x40c`; a1h |

## 7. Power management unit (PMU) and reset

| fact | value | source |
|---|---|---|
| PMU base (used by the Linux kernel) | **`0x1046_0000`** | `kernel:arch/arm64/mach-exynos/include/mach/map.h:103`, mapped at `kernel:arch/arm64/mach-exynos/common.c:453-454` |
| Conflict | a firmware-only CAL header says `0x105C_0000` (that address is `EXYNOS_PA_CHIPID5` in `map.h:77`). We trust the kernel's iodesc. | `kernel:arch/arm64/mach-exynos/include/mach/pmu_cal_sys_exynos7580.h:20-22` |
| Software reset | write 1 to `PMU+0x400` (SWRESET) | `regs-pmu-exynos7580.h:95`; `kernel:arch/arm64/mach-exynos/common.c:819-820` |
| Reset status | `PMU+0x404` (RST_STAT). S-Boot logs it on every boot: seen `0x10000` = PINRST (keys held ~7 s) and `0x20000000` = SW_RST. Watchdog reset of `0x101C0000`: **`0x800000`**, which S-Boot prints as `WDT2_RST (0x800000)` (`a1h:last_kmsg.txt:22721`, probe record `RST_STAT at entry`). The kernel source defines no RST_STAT bit names. | `regs-pmu-exynos7580.h:96`; `hw:last_kmsg.txt` (`s5p_check_upload` lines); `hw:sboot_log_excerpt.txt:159` |
| Reboot to recovery (Samsung path) | `PMU+0x808` (INFORM2) = `0x12345678` ("don't enter LPM"), `PMU+0x80C` (INFORM3) = `0x12345670` + mode 4 = `0x12345674`, then SWRESET. The generic Exynos `INFORM_RECOVERY 0xf` path in `common.c` is not what S-Boot reads on this phone (the A5 port uses the Samsung value and reached TWRP). After SWRESET it works (`a1:` run; S-Boot: "INFORM3 = 12345674 ... setting REBOOT_MODE to 4", `hwlogs/a1-probe-20261208-180437/last_kmsg.txt:23096`). **A watchdog reset clears INFORM3** ("INFORM3 = 0 ... skip", `a1h:last_kmsg.txt:22894`), so after a watchdog reset S-Boot boots BOOT again: a hang loops until the user holds the TWRP keys. | `kernel:arch/arm64/mach-exynos/include/mach/regs-pmu-exynos7580.h:136-137`; `kernel:drivers/staging/samsung/sec_reboot.c:118,123,141,162-164` |

Rule 4 (no PMIC/clock changes) was lifted on 2026-12-08; values must come from the cited DT/kernel tables.

## 8. Storage

| fact | value | source |
|---|---|---|
| eMMC controller | `dwmmc0` @ **`0x1354_0000`**, SPI 245, `samsung,exynos7580-dw-mshc`, 8-bit, HS200/HS400 ("ddr200") | `QDTSI:673-681`; `DTS:41-88` |
| eMMC partitions by name | `/dev/block/platform/13540000.dwmmc0/by-name/{BOOT,RECOVERY,SYSTEM,CACHE,USERDATA,EFS,CPEFS,OTA,RADIO,PERSISTENT,...}` | `common:ramdisk/etc/fstab.samsungexynos7580:7-16`; `common:system_prop.mk:42`; `common:ramdisk/etc/init.baseband.rc:2` |
| Full partition list | 23 partitions: BOTA0/1, EFS, CPEFS, m9kefs1-3, CARRIER, PARAM, **BOOT=mmcblk0p10 (32 MiB)**, RECOVERY=p11 (38 MiB), OTA, CDMA-RADIO, RADIO, TOMBSTONES, DNT, PERSISTENT, PERSDATA, RESERVED2, SYSTEM, CACHE, HIDDEN, USERDATA; eMMC 15028 MiB, plus boot0/boot1/rpmb | `hw:by_name.txt`; `hw:proc_partitions.txt` |
| BOOT partition size (LineageOS build limit) | 33554432 bytes (32 MiB) | `device:BoardConfig.mk:42` |
| RECOVERY partition size | 39845888 bytes | `device:BoardConfig.mk:44` |
| **microSD controller** | `dwmmc2` @ **`0x1356_0000`**, SPI 247, 4-bit, SDR104, card detect GPIO `gpa3-1`, "hybrid SD slot" (shares the tray with SIM 2) | `QDTSI:709-717`; `DTS:127-164`; `common:ramdisk/etc/fstab.samsungexynos7580:19` |
| `dwmmc1` @ `0x1355_0000`, SPI 246 | 4-bit, `cd-type-external`; **probably** the Wi-Fi SDIO (inferred from the `brcm-wlan` node, not proven) | `QDTSI:698-707`; `DTS:90-125`; `QDTSI:684-691` |
| IP | Synopsys DesignWare MMC, Exynos glue: `CONFIG_MMC_DW_EXYNOS=y`, 64-bit IDMAC | `DEFCONFIG:2880-2886`; `kernel:drivers/mmc/host/dw_mmc-exynos.c:1740` |
| SD clocks/regulators left on by S-Boot? | **UNKNOWN** (needed in M4) | – |

## 9. Display

| fact | value | source |
|---|---|---|
| Panel | Samsung **S6E3AA2**, 720×1280, 59×105 mm, 60 Hz | `DTS:1286-1290`; `DEFCONFIG:2388` |
| Interface | MIPI DSI, 4 lanes, `dsim@0x1480_0000` | `QDTSI:1075-1100` |
| Display controller | DECON-INT `decon_fb@0x1483_0000`, size `0x8000`, IRQs 203/201/202 | `QDTSI:984-991` |
| **Panel mode** | **`psr_mode = 2` = MIPI _command_ mode.** The panel has its own frame memory, so writing to a framebuffer in RAM doesn't change the screen until DECON is told to send a frame. | `DTS:1241` |
| Bootloader framebuffer handover | Not used by LineageOS (`# CONFIG_DECON_USE_BOOTLOADER_FB is not set`). The driver only supports it in **video** mode. | `DEFCONFIG:2381`; `kernel:drivers/video/exynos/decon_7580/decon_core.c:4638-4641` |
| Framebuffer S-Boot leaves programmed | **`0x67000000`** (`s3cfb.bootloaderfb=` on S-Boot's cmdline; in plain System RAM). S-Boot drives DECON in **command mode with hw trigger** (the panel's TE signal starts each frame), drawing `logo.jpg`. The Linux mode is 720×1280, 32 bpp, stride 2880 B. **Pixel format and whether HW trigger keeps running after handoff: UNKNOWN; this is the first M1 experiment.** | `hw:proc_cmdline.txt`; `hw:sboot_log_excerpt.txt:199`; `hw:display_sysfs.txt` |
| GPU | Mali at `0x1140_0000` (Mali-T720 per the user; **model UNKNOWN in DT**). No driver planned. | `QDTSI:972` |

## 10. Input

| fact | value | source |
|---|---|---|
| Power key | `gpa2-7`, KEY_POWER | `DTS:172-175` |
| Volume down | `gpa2-1` | `DTS:179-182` |
| Volume up | `gpa2-0` | `DTS:185-188` |
| Home (physical) | `gpa2-5`, KEY_HOMEPAGE | `DTS:191-194` |
| GPIO bank `gpa*` lives in | `pinctrl@139B0000` (alive block) | `kernel:arch/arm64/boot/dts/exynos7580-pinctrl.dtsi:16-47` |
| Touchscreen | Imagis **IST3032C**, I2C addr `0x50` on `i2c@1385_0000` (i2c_2), IRQ `gpa1-1` | `DTS:419-437`; `DEFCONFIG:1530` |
| Touch I2C controller | `samsung,s3c2440-i2c` at `0x1385_0000`, SPI 426, pins `i2c7_bus` = `gpc5-3`/`gpc5-2`, function 2, pull-up 3 (**not** the A5's GPC3) | `QDTSI:585-595`; `kernel:arch/arm64/boot/dts/exynos7580-pinctrl.dtsi:665-670` |
| gpc5 / gpa1 registers | gpc5 = bank `0xA0` of `pinctrl@139C0000` (CON `+0xA0`, DAT `+0xA4`, PUD `+0xA8`); gpa1 = bank `0x20` of `pinctrl@139B0000` (DAT `+0x24`) | `kernel:drivers/pinctrl/pinctrl-exynos.c:1629,1674` (bank_type_2/3 offsets `:49-58`) |
| Touch IRQ | `gpa1-1` falling edge | `DTS:429`; `kernel:drivers/input/touchscreen/imagis_30xxc/ist30xxc.c:1653` |
| Touch power | `tsp_avdd` = S2MPU03 (`s2mpu03_pmic@66`) **LDO33**, 3.3 V, `regulator-boot-on` (same rail as the A5's touch) | `DTS:432,666-667,885-890` |
| PMIC bus | `s2mpu03_pmic@66` sits under `hsi2c@104c0000` (MIF HSI2C3, `exynos5-hsi2c`, pins `gpm0-1`/`gpm0-0` function 2, pull-up 3; gate `pclk_hsi2c3` = `EN_PCLK_MIF` (CMU_MIF `0x1043_0000`+`0x900`) bit 27). TWRP on this phone: `/sys/devices/104c0000.hsi2c/i2c-3`, client `3-a066` `s2mpu03-pmic` | `DTS:631,666-667`; `kernel:arch/arm64/boot/dts/exynos7580.dtsi:749-761`; `kernel:arch/arm64/boot/dts/exynos7580-pinctrl.dtsi:461-475`; `kernel:drivers/clk/samsung/clk-exynos7580.c:1397-1398`; `kernel:arch/arm64/mach-exynos/include/mach/regs-clock-exynos7580.h:315` |
| LDO33 control | register `L33CTRL` = `0x4E` (`L22CTRL` = `0x43` + 11), enable bits 7:6 (`0xC0`), voltage 5:0 = 1.8 V + n × 25 mV (3.3 V = `0x3C`); ID register `0x00`. In TWRP `tsp_avdd` reads `enabled`, 3,300,000 µV (Linux's touch driver turns it on) | `kernel:include/linux/mfd/samsung/s2mpu03.h:18-19,69,80,140,145,148,160`; `kernel:drivers/regulator/s2mpu03.c:395` |
| IST3032C report registers | interrupt message `0xB00B0104` (bits 11:10 set = report, 15:12 finger count, 9:0 ids, 31:24 checksum); coordinates `0xB00B0108` (burst bit 27), y 11:0, x 23:12; 4-byte big-endian address, then read | `kernel:drivers/input/touchscreen/imagis_30xxc/ist30xxc.h:279-311,375-378`; `ist30xxc_sys.c:167-195`; `ist30xxc.c` (irq thread, `check_valid_coord`) |
| Touch coordinate range | UNKNOWN (firmware-defined; expected 720×1280). Find out: `A3XELTE TOUCH: finger … x= y=` lines while touching the corners | – |
| Capacitive back/recent keys | ABOV `mc96ft18xx` on GPIO-I2C | `DTS:453`; `DEFCONFIG:1455` |

## 11. Boot chain and boot image (details: `dev/a3xelte-bootimg.md`)

| fact | value | source |
|---|---|---|
| Header | Android boot header **v0**, page size **2048**, word at offset 40 = `dt_size` | `hwsamsung:dtbhtool/bootimg.h:28-50`; `common:BoardConfigCommon.mk:62` |
| Header load addresses | base `0x10000000`, kernel +`0x8000`, ramdisk +`0x01000000`, tags +`0x100` | `common:BoardConfigCommon.mk:60-61` |
| Does S-Boot honour those addresses? | **No.** It loads the whole image (header included) at **`0x40204800`**, so the kernel runs at **`0x40205000`**. It copies the ramdisk to **`0x42000000`** and the selected DTB to **`0x48000000`**. | `hw:sboot_log_excerpt.txt:221,256,298-300`; `hw:proc_iomem.txt:56` |
| Kernel `TEXT_OFFSET` | **`0x205000`** (Linux default is 0x80000), written into the arm64 Image header | `kernel:arch/arm64/Makefile:54`; `kernel:arch/arm64/kernel/head.S:110-124` |
| Size limit that follows | header+kernel+ramdisk+dt are loaded in one piece from `0x40204800`, and the ramdisk target is `0x42000000`. Keep the **whole image below ~29.9 MiB** (`0x42000000-0x40204800`) to avoid an overlapping copy, even though the partition is 32 MiB. (Inferred, not tested.) | same |
| Entry conditions (Linux arm64 protocol) | MMU off, D-cache off, `x0` = DTB physical address | `kernel:arch/arm64/kernel/head.S:96-98` |
| Cmdline in boot.img | ignored by S-Boot (LineageOS comment) | `common:BoardConfigCommon.mk:64` |
| Device tree | separate `dt.img` in Samsung **DTBH** format; platform code `0x50a6` ("android"), subtype code `0x217584da` ("samsung") | `common:BoardConfigCommon.mk:65-66`; `common:include/samsung_dtbh.h:21-28`; `hwsamsung:dtbhtool/dtbtool.txt` |
| Trailer | literal `SEANDROIDENFORCE` appended (otherwise S-Boot shows a warning) | `hwsamsung:mkbootimg.mk:73` |
| Does S-Boot block unsigned images? | **No.** For the custom recovery it logs `Verify_Binary_Signature: failed` → `Set invalid sign flag` and boots anyway. The warranty bit is already set. We expect the same for BOOT (confirm in M1). | `hw:sboot_log_excerpt.txt:221-228` |
| Secondary CPUs at entry | With PSCI, only CPU0 should enter, but head.S still parks any CPU with MPIDR≠0 (`kernel:arch/arm64/kernel/head.S:127-130`). **The M1 shim must do the same.** | – |

## 12. PMIC, clocks and other blocks (rule 4 lifted 2026-12-08)

PMIC **S2MPU03** at I2C `0x66` (`DTS:666-667`, regulators `DTS:694-935`), S2MU003 charger/flash MFD (`DTS:579`), fuel gauge, CPU DVFS,
modem, Wi-Fi, NFC, camera. Rule 4 was lifted by the owner on 2026-12-08: regulator and clock changes are allowed, using values from these DT nodes and the Samsung kernel tables.

## 13. Debug memory and no-UART feedback channels (observed on hardware)

| region / channel | value | source |
|---|---|---|
| sec_debug magic page | `0x40000000`, 0x1000. S-Boot reads `MAGIC` here to decide on upload (ramdump) mode. **Never write it.** | `hw:dmesg.txt:41`; `hw:sboot_log_excerpt.txt:159` |
| Exynos-snapshot area (`ess_setup`) | `0x46000000`, 16 MiB | `hw:dmesg.txt:45` |
| ramoops (pstore) | `0x46E00000`, 2 MiB; `/sys/fs/pstore` was empty | `hw:dmesg.txt:389`; `hw:pstore.txt` |
| TIMA / AVC logs | `0x47402000` (2 MiB), `0x47604000` (256 KiB) | `hw:proc_cmdline.txt` |
| **S-Boot's own log** | S-Boot writes its console text into the RAM log that the next Linux kernel copies out as **`/proc/last_kmsg`**. TWRP shows complete S-Boot runs. This is how we read `RST_STAT`, load addresses and DECON mode without a UART. | `hw:last_kmsg.txt`; `hw:sboot_log_excerpt.txt` |
| Reset reason on cmdline | `sec_debug.reset_reason=7` (RPON). The code names are 1 SPON, 2 WPON (watchdog), 3 DPON, 4 KPON, 5 MPON, 6 PPON, 7 RPON, 8 BPON, 9 NPON, 10 TPON (`/proc/reset_reason` doesn't exist in TWRP, but the cmdline value does) | `hw:proc_cmdline.txt`; `kernel:drivers/staging/samsung/sec_debug_reset_reason.c:22-31,45-63` |
| RAM content across a warm reset | Survives, with **some bit errors** (e.g. `swcpper` for `swapper` in old `last_kmsg` entries). Anything our shim leaves in RAM for TWRP to read **needs a checksum and redundancy**. | `hw:last_kmsg.txt` |
| `/dev/mem` in TWRP | absent (busybox `devmem` exists but has nothing to open) | `hw:devmem.txt` |

## 14. A1 probe results (hardware, 2026-12-08)

Evidence: `hwlogs/a1-probe-20261208-180437/` (probe, self-reboot to TWRP) and
`hwlogs/a1-hold-20261208-180836/` (hold, watchdog resets). Decoded records are in `probe_record.txt`.

| fact | value | source |
|---|---|---|
| CPU | MIDR `0x410fd033` (Cortex-A53 r0p3), boot CPU MPIDR `0x80000000` | a1 |
| Memory model | ID_AA64MMFR0 `0x1122` (4 KiB granule yes, 16 KiB no), PFR0 `0x2222` | a1 |
| 4 KiB MMU | enabled from our tables: TCR `0x80a03520`, SCTLR `0x30c5183f` (identical to the A5 result) | a1 `result 0x4` |
| pclk_wdt gate | already on (`0x139F0900` = `0xdff`), the probe did not write it | a1 `PERIS gate` |
| Log page `0x469FF000` | survives SWRESET and watchdog reset (both copies, checksums OK). **Risk:** it lies in the ESS `log_kernel` ring, and the ring write pointer moved from `0x469bc8f3` to `0x46811bbe` between the runs, so it passes over this page. A later record can be overwritten by S-Boot/kernel log text | a1, a1h `ESS write pointer` |
| Time from `adb reboot` in TWRP to TWRP again (probe) | 27 s | session timing |

