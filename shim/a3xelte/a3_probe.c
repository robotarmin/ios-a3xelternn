/* SPDX-License-Identifier: GPL-2.0-only
 *
 * a3xelte (SM-A310F) milestone A1 probe body. New code; register facts are
 * cited from the Samsung reference kernel (see docs/a3xelte-hardware.md):
 *   PMU 0x10460000: SWRESET +0x400, RST_STAT +0x404, AUTOMATIC_DISABLE_WDT
 *     +0x408, MASK_WDT_RESET_REQUEST +0x40c, INFORM2 +0x808, INFORM3 +0x80c
 *     (mach-exynos/include/mach/regs-pmu-exynos7580.h:95-98,136-137)
 *   CPU_WDTRESET bit 23, APL_WDTRESET bit 24 (same header :1356-1357);
 *     reset enable sequence: mach-exynos/pmu.c:174-209 (type 0)
 *   Watchdog of this quad SoC 0x101c0000, type 0 (exynos7580-q.dtsi:729-737)
 *   WTCON/WTDAT/WTCNT +0/+4/+8; RSTEN bit0, DIV[4:3], ENABLE bit5,
 *     PRESCALE[15:8] (drivers/watchdog/s3c2410_wdt.h)
 *   pclk_wdt gate: CMU_PERI 0x139f0000 + 0x900 bit 1
 *     (regs-clock-exynos7580.h:32,394; clk-exynos7580.c:1252)
 *   Reboot to recovery: INFORM2 = 0x12345678, INFORM3 = 0x12345670 | 4,
 *     then SWRESET = 1 (staging/samsung/sec_reboot.c:118,123,141,162-164;
 *     mach-exynos/common.c:820)
 *
 * Writes: the log page 0x469ff000 (last page of the ESS log_kernel buffer,
 * the page the A5 port used), the PMU/watchdog/clock-gate registers above.
 * No storage, display, PMIC regulator or clock-rate register is touched.
 *
 * Log record, little-endian u64 words, at 0x469ff000 and again at +2 KiB;
 * the layout is mirrored in tools/a3xelte-read-probe-log.py.
 */
#include <stdint.h>

#define LOG_PA 0x469ff000UL
#define LOG_COPY 256U          /* second copy, in words (+2 KiB) */
#define PMU 0x10460000UL
#define WDT 0x101c0000UL
#define PERIS_GATE 0x139f0900UL
#define CPU_WDTRESET (1U << 23)
#define APL_WDTRESET (1U << 24)
#define WTCON_ARM ((0xffU << 8) | (3U << 3) | (1U << 5) | 1U) /* /256, /128, on, reset */
#define CNT_HZ_DTS 26000000ULL /* arch timer clock-frequency in our DTS */

#ifndef A3_PROBE_HOLD
#define A3_PROBE_HOLD 0
#endif

enum {
    L_SIG, L_EL, L_SCTLR, L_X0, L_IMAGE, L_MPIDR, L_MMFR0, L_PFR0, L_CNTFRQ,
    L_FDT_MAGIC, L_RESULT, L_TCR, L_SCTLR_AFTER, L_MIDR, L_RST_STAT,
    L_INFORM3, L_AUTODIS, L_MASK, L_WTCON0, L_WTDAT0, L_WTCNT0, L_PERIS0,
    L_WTCON1, L_WTCNT1, L_CNTPCT1, L_CNTPCT2, L_WTCNT2, L_VBAR, L_X1, L_X2,
    L_X3, L_ESS_PTR, L_VARIANT, L_STAGE, L_LOOPS, L_CHECKSUM, L_WORDS
};

/* Progress, written as it happens so a hang leaves the last step behind. */
enum {
    S_LOG = 1, S_RECOVERY_SET, S_WDT_ARMED, S_REGS, S_COUNTERS, S_MMU_TRY,
    S_DONE, S_HOLDING
};

#define MRS(reg) ({ uint64_t v_; __asm__ volatile("mrs %0, " #reg : "=r" (v_)); v_; })

extern int a5_enable_4k(void);
extern char _start[];
void a3_probe(uint64_t x0, uint64_t x1, uint64_t x2, uint64_t x3,
              uint64_t el, uint64_t sctlr) __attribute__((noreturn));

static inline uint32_t rd32(uintptr_t a)
{
    return *(volatile uint32_t *)a;
}

static inline void wr32(uintptr_t a, uint32_t v)
{
    *(volatile uint32_t *)a = v;
    __asm__ volatile("dsb sy" : : : "memory");
}

static void cache_op_page(int clean)
{
    uint64_t ctr = MRS(CTR_EL0);
    uintptr_t line = 4UL << ((ctr >> 16) & 0xf);
    for (uintptr_t p = LOG_PA; p < LOG_PA + 4096; p += line) {
        if (clean)
            __asm__ volatile("dc civac, %0" : : "r" (p) : "memory");
        else
            __asm__ volatile("dc ivac, %0" : : "r" (p) : "memory");
    }
    __asm__ volatile("dsb sy" : : : "memory");
}

void a3_probe(uint64_t x0, uint64_t x1, uint64_t x2, uint64_t x3,
              uint64_t el, uint64_t sctlr)
{
    volatile uint64_t *log = (volatile uint64_t *)LOG_PA;

    /* 0. A watchdog reset clears INFORM3, so S-Boot starts BOOT again
     *    (hwlogs/a1-hold-20261208-180836: "WDT2_RST (0x800000)", then
     *    "INFORM3 = 0"). If that is why we are running, do not repeat the
     *    test: leave the log page (the hung run's record) untouched and go
     *    to TWRP through SWRESET, which keeps INFORM3. */
    if (rd32(PMU + 0x404) & CPU_WDTRESET) {
        wr32(PMU + 0x808, 0x12345678U);
        wr32(PMU + 0x80c, 0x12345674U);
        wr32(PMU + 0x400, 1);
        for (;;)
            __asm__ volatile("wfe");
    }

    /* 1. Log page: drop stale lines, zero, mark. MMU is off here, so these
     *    stores go straight to DRAM and survive a later watchdog reset. */
    cache_op_page(0);
    for (unsigned i = 0; i < 512; ++i)
        log[i] = 0;
    log[L_SIG] = 0x313030554e583341ULL; /* "A3XNU001" */
    log[L_VARIANT] = A3_PROBE_HOLD;
    log[L_EL] = el;
    log[L_SCTLR] = sctlr;
    log[L_X0] = x0;
    log[L_X1] = x1;
    log[L_X2] = x2;
    log[L_X3] = x3;
    log[L_IMAGE] = (uintptr_t)_start;
    log[L_STAGE] = S_LOG;

    /* 2. Any reset from here on should land in TWRP. */
    log[L_INFORM3] = rd32(PMU + 0x80c);
    log[L_RST_STAT] = rd32(PMU + 0x404);
    wr32(PMU + 0x808, 0x12345678U);
    wr32(PMU + 0x80c, 0x12345674U);
    log[L_STAGE] = S_RECOVERY_SET;

    /* 3. Arm the watchdog (safety rule 5) with the largest timeout. */
    uint32_t peris = rd32(PERIS_GATE);
    uint32_t autodis = rd32(PMU + 0x408), mask = rd32(PMU + 0x40c);
    log[L_PERIS0] = peris;
    log[L_AUTODIS] = autodis;
    log[L_MASK] = mask;
    if (!(peris & 2U))
        wr32(PERIS_GATE, peris | 2U);
    log[L_WTCON0] = rd32(WDT + 0);
    log[L_WTDAT0] = rd32(WDT + 4);
    log[L_WTCNT0] = rd32(WDT + 8);
    wr32(WDT + 0, 0);
    wr32(WDT + 4, 0xffffU);
    wr32(WDT + 8, 0xffffU);
    wr32(PMU + 0x408, autodis & ~(CPU_WDTRESET | APL_WDTRESET));
    wr32(PMU + 0x40c, mask & ~CPU_WDTRESET);
    wr32(WDT + 0, WTCON_ARM);
    log[L_WTCON1] = rd32(WDT + 0);
    log[L_WTCNT1] = rd32(WDT + 8);
    log[L_STAGE] = S_WDT_ARMED;

    /* 4. Identity registers. */
    log[L_MIDR] = MRS(MIDR_EL1);
    log[L_MPIDR] = MRS(MPIDR_EL1);
    log[L_MMFR0] = MRS(ID_AA64MMFR0_EL1);
    log[L_PFR0] = MRS(ID_AA64PFR0_EL1);
    log[L_CNTFRQ] = MRS(CNTFRQ_EL0);
    log[L_VBAR] = el == 1 ? MRS(VBAR_EL1) : 0;
    log[L_ESS_PTR] = rd32(0x46000200UL);
    log[L_STAGE] = S_REGS;

    /* 5. Arch counter vs watchdog counter over ~0.1 s (if the counter
     *    runs at the DTS 26 MHz). The loop is capped in case it is stopped. */
    uint64_t c1 = MRS(CNTPCT_EL0), c2 = c1, loops = 0;
    while (c2 - c1 < CNT_HZ_DTS / 10 && loops < (1ULL << 22)) {
        c2 = MRS(CNTPCT_EL0);
        ++loops;
    }
    log[L_WTCNT2] = rd32(WDT + 8);
    log[L_CNTPCT1] = c1;
    log[L_CNTPCT2] = c2;
    log[L_LOOPS] = loops;
    log[L_STAGE] = S_COUNTERS;

    /* 6. FDT magic and the 4 KiB MMU test (EL1 only, as in the A5 probe). */
    if (x0 && !(x0 & 7)) {
        uint32_t raw = *(volatile uint32_t *)(uintptr_t)x0;
        log[L_FDT_MAGIC] = raw;
        if (__builtin_bswap32(raw) == 0xd00dfeedU)
            log[L_RESULT] = 3;
    }
    if (el == 1) {
        log[L_STAGE] = S_MMU_TRY;
        int r = a5_enable_4k();
        if (r == 0) {
            log[L_RESULT] = 4;
            log[L_TCR] = MRS(TCR_EL1);
            log[L_SCTLR_AFTER] = MRS(SCTLR_EL1);
        } else {
            log[L_RESULT] = (uint64_t)(int64_t)r;
        }
    } else {
        log[L_RESULT] = (uint64_t)-16; /* not EL1: MMU test skipped */
    }

    /* 7. Checksum, second copy, flush. */
    log[L_STAGE] = A3_PROBE_HOLD ? S_HOLDING : S_DONE;
    uint64_t sum = 0;
    for (unsigned i = 0; i < L_CHECKSUM; ++i)
        sum = (sum << 1 | sum >> 63) ^ log[i];
    log[L_CHECKSUM] = sum;
    for (unsigned i = 0; i < L_WORDS; ++i)
        log[LOG_COPY + i] = log[i];
    __asm__ volatile("dmb sy" : : : "memory");
    cache_op_page(1);

    /* 8. probe: reboot to TWRP now. hold: wait; the watchdog must reset. */
    if (!A3_PROBE_HOLD)
        wr32(PMU + 0x400, 1);
    for (;;)
        __asm__ volatile("wfe");
}
