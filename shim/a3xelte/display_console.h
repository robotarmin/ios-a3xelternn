/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef A3XELTE_DISPLAY_CONSOLE_H
#define A3XELTE_DISPLAY_CONSOLE_H

#include <stdint.h>

/* Bounded Exynos7580 display handoff. Diagnostics occupy log[64..95].
 * quiet != 0: scan out the Apple logo from LOGO_FB (0x67400000) instead of
 * the console at FB_BASE; the kernel draws its text unseen into FB_BASE and
 * points DECON back at FB_BASE with its first presented frame (xnu 543). */
int a3_display_console_start(volatile uint64_t *log, int quiet);

#endif
