/* SPDX-License-Identifier: GPL-2.0-only
 * SM-A310F watchdog and recovery helpers for the a3xelte loader.
 * Facts and sources: AGENTS.md "Hardware and boot facts" (A1 probe and DT sources in git history)
 * section 6-7. Hardware-verified by A1 (hwlogs/a1-*): 0xFFFF at /256 /128 is
 * about 32 s; a watchdog reset shows as RST_STAT bit 23 (S-Boot "WDT2_RST")
 * and clears INFORM3.
 */
#ifndef A3XELTE_LOADER_WATCHDOG_H
#define A3XELTE_LOADER_WATCHDOG_H
#include <stdint.h>

#define A3_PMU 0x10460000UL
#define A3_WDT 0x101c0000UL /* quad-core watchdog, reset type 0 */
#define A3_CPU_WDTRESET (1U << 23)
#define A3_APL_WDTRESET (1U << 24)

static inline void a3_wr32(uintptr_t a, uint32_t v)
{
    *(volatile uint32_t *)a = v;
    __asm__ volatile("dsb sy" : : : "memory");
}

static inline uint32_t a3_rd32(uintptr_t a)
{
    return *(volatile uint32_t *)a;
}

/* Next reset of any kind except a watchdog reset starts TWRP. */
static inline void a3_set_recovery(void)
{
    a3_wr32(A3_PMU + 0x808, 0x12345678U);
    a3_wr32(A3_PMU + 0x80c, 0x12345674U);
}

/* Arm with the longest timeout (~32 s). Nothing after the loader services it,
 * so a kernel that has not taken over the watchdog is reset, the loader's
 * entry check sees the watchdog reset and goes to TWRP. */
static inline void a3_watchdog_arm(void)
{
    uint32_t autodis = a3_rd32(A3_PMU + 0x408), mask = a3_rd32(A3_PMU + 0x40c);
    a3_wr32(A3_WDT + 0, 0);
    a3_wr32(A3_WDT + 4, 0xffffU);
    a3_wr32(A3_WDT + 8, 0xffffU);
    a3_wr32(A3_PMU + 0x408, autodis & ~(A3_CPU_WDTRESET | A3_APL_WDTRESET));
    a3_wr32(A3_PMU + 0x40c, mask & ~A3_CPU_WDTRESET);
    a3_wr32(A3_WDT + 0, (0xffU << 8) | (3U << 3) | (1U << 5) | 1U);
}

/* Reload WTCNT from WTDAT while the loader copies the kernel. */
static inline void a3_watchdog_keepalive(void)
{
    a3_wr32(A3_WDT + 8, 0xffffU);
}
#endif
