/* SPDX-License-Identifier: GPL-2.0-only
 * Minimal Samsung EL1/MMU-off loader for mkpayload.py version 1.
 * a3xelte (SM-A310F) copy of shim/a5xelte/xnu_boot.c: our watchdog, our
 * 640 MiB RAM window, 720x1280 display console. Single CPU, 4 KiB XNU.
 */
#include <stdint.h>
#include "../fdt.h"
#include "display_console.h"
#include "watchdog.h"

#define LOG_BASE 0x469ff000UL
/* a3xelte (SM-A310F) XNU window, 640 MiB of plain System RAM: above S-Boot's
 * framebuffer (0x67000000 + 720*1280*4) and below the modem carve-out at
 * 0x90000000 (AGENTS.md, hardware facts; live DT reserved-memory
 * starts at 0x99000000). A2 used 0x80000000-0x90000000. The BOOT payload
 * (S-Boot puts it at 0x42000000) must end below RAM_BASE: checked below. */
#define RAM_BASE 0x68000000UL
#define RAM_END  0x90000000UL
#define PAGE_SIZE 4096UL
#define BOOT_LINE_LENGTH 608

struct payload_seg {
    uint64_t vmaddr, vmsize, file_off, file_size;
};
struct payload {
    char magic[8];
    uint32_t version, nsegs;
    uint64_t virt_base, entry_va, adt_off, adt_size, kernel_end;
    uint64_t phys_base, mem_size;
    char cmdline[BOOT_LINE_LENGTH];
    struct payload_seg segs[];
};
struct boot_video {
    uint64_t v_baseAddr, v_display, v_rowBytes, v_width, v_height, v_depth;
};
struct boot_args {
    uint16_t Revision, Version;
    uint64_t virtBase, physBase, memSize, topOfKernelData;
    struct boot_video Video;
    uint32_t machineType;
    uint64_t deviceTreeP;
    uint32_t deviceTreeLength;
    char CommandLine[BOOT_LINE_LENGTH];
    uint64_t bootFlags, memSizeActual;
};

_Static_assert(__builtin_offsetof(struct payload, segs) == 0x2a8, "payload layout");
_Static_assert(__builtin_offsetof(struct boot_args, CommandLine) == 108, "boot_args layout");
_Static_assert(sizeof(struct boot_args) == 736, "boot_args size");

static void zero_bytes(uintptr_t dst, uint64_t size)
{
    /* MMU-off byte stores make large kernel BSS ranges unnecessarily slow. */
    if (!(dst & 7)) {
        volatile uint64_t *words = (volatile uint64_t *)dst;
        while (size >= 8) {
            if (!((uintptr_t)words & 0xffffU)) a3_watchdog_keepalive();
            *words++ = 0;
            size -= 8;
        }
        dst = (uintptr_t)words;
    }
    volatile uint8_t *d = (volatile uint8_t *)dst;
    for (uint64_t i = 0; i < size; ++i)
    {
        if (!(i & 0xffffU)) a3_watchdog_keepalive();
        d[i] = 0;
    }
}

static void copy_bytes(uintptr_t dst, uintptr_t src, uint64_t size)
{
    /* Payload segments are eight-byte aligned; keep an exact bounded tail. */
    if (!((dst | src) & 7)) {
        volatile uint64_t *dw = (volatile uint64_t *)dst;
        volatile const uint64_t *sw = (volatile const uint64_t *)src;
        while (size >= 8) {
            if (!((uintptr_t)dw & 0xffffU)) a3_watchdog_keepalive();
            *dw++ = *sw++;
            size -= 8;
        }
        dst = (uintptr_t)dw;
        src = (uintptr_t)sw;
    }
    volatile uint8_t *d = (volatile uint8_t *)dst;
    volatile const uint8_t *s = (volatile const uint8_t *)src;
    for (uint64_t i = 0; i < size; ++i)
    {
        if (!(i & 0xffffU)) a3_watchdog_keepalive();
        d[i] = s[i];
    }
}

static void clean_bytes(uintptr_t start, uintptr_t end)
{
    uint64_t ctr;
    __asm__ volatile("mrs %0, CTR_EL0" : "=r" (ctr));
    uintptr_t line = 4UL << ((ctr >> 16) & 0xf);
    for (uintptr_t p = start & ~(line - 1); p < end; p += line)
    {
        if (!(p & 0xffffU)) a3_watchdog_keepalive();
        __asm__ volatile("dc cvac, %0" : : "r" (p) : "memory");
    }
    __asm__ volatile("dsb sy" : : : "memory");
}

/* Console copy for XNU patch 0301 (boot-arg a3ram=). The window lies in the
 * ESS log_kernel buffer 0x46800000-0x469fefff (TWRP /proc/last_kmsg) about
 * 1 MiB ahead of S-Boot's write pointer at 0x46000200 (A1: ESS write pointer),
 * so the S-Boot runs before TWRP do not reach it. Returns 0 if the pointer is
 * not inside the buffer. */
#define ESS_PTR 0x46000200UL
#define KLOG_BASE 0x46800000UL
#define KLOG_USABLE 0x1ff000UL /* last page is this loader's log */
#define A3RAM_SIZE 0x40000UL
static uintptr_t a3ram_window(void)
{
    uintptr_t ptr = a3_rd32(ESS_PTR);
    if (ptr < KLOG_BASE || ptr >= KLOG_BASE + 0x200000UL)
        return 0;
    uintptr_t off = ((ptr - KLOG_BASE + 0x100000UL) & 0x1fffffUL) & ~0xfffUL;
    if (off + A3RAM_SIZE > KLOG_USABLE)
        off = 0;
    return KLOG_BASE + off;
}

static unsigned append_hex(volatile char *dst, unsigned pos, const char *key, uint64_t v)
{
    while (*key && pos < BOOT_LINE_LENGTH - 1)
        dst[pos++] = *key++;
    for (int sh = 60; sh >= 0; sh -= 4) {
        unsigned d = (v >> sh) & 0xf;
        if (pos < BOOT_LINE_LENGTH - 1)
            dst[pos++] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
    dst[pos] = 0;
    return pos;
}

static int magic_ok(const char *value)
{
    const char *want = "SWEETXNU";
    for (unsigned i = 0; i < 8; ++i)
        if (value[i] != want[i])
            return 0;
    return 1;
}

static uintptr_t align_page(uintptr_t value)
{
    return (value + PAGE_SIZE - 1) & ~(PAGE_SIZE - 1);
}

/* Returns entry PA or zero. Status is kept in reserved RAM for TWRP. */
uintptr_t a3_prepare_xnu(uintptr_t fdt, volatile uint64_t *log)
{
    /* SM-A310F: arm our watchdog (~32 s) instead of stopping S-Boot's. */
    log[21] = a3_rd32(A3_WDT + 0);
    a3_set_recovery();
    a3_watchdog_arm();
    log[22] = a3_rd32(A3_WDT + 0);
    log[23] = a3_rd32(A3_WDT + 4);
    log[24] = a3_rd32(A3_WDT + 8);
    uint64_t rd_start, rd_end;
    log[10] = (uint64_t)-1;
    if (!fdt_chosen_u64(fdt, "linux,initrd-start", &rd_start) ||
        !fdt_chosen_u64(fdt, "linux,initrd-end", &rd_end) ||
        rd_start < 0x40000000ULL || rd_end > RAM_BASE || rd_end <= rd_start)
        return 0;
    log[11] = rd_start;
    log[12] = rd_end;

    const struct payload *p = (const struct payload *)(uintptr_t)rd_start;
    uint64_t length = rd_end - rd_start;
    log[10] = (uint64_t)-2;
    if (length < sizeof(*p) || !magic_ok(p->magic) || p->version != 1 ||
        !p->nsegs || p->nsegs > 32 ||
        __builtin_offsetof(struct payload, segs) + p->nsegs * sizeof(struct payload_seg) > length ||
        p->adt_off > length || p->adt_size > length - p->adt_off)
        return 0;
    log[10] = (uint64_t)-3;
    if (p->phys_base < RAM_BASE || p->phys_base >= RAM_END ||
        !p->mem_size || p->mem_size > RAM_END - p->phys_base ||
        p->entry_va < p->virt_base || p->kernel_end < p->virt_base)
        return 0;
    log[13] = p->phys_base;
    log[14] = p->mem_size;
    uintptr_t memory_end = p->phys_base + p->mem_size;
    uintptr_t kernel_end = p->phys_base + (p->kernel_end - p->virt_base);
    if (kernel_end >= memory_end)
        return 0;

    for (uint32_t i = 0; i < p->nsegs; ++i) {
        const struct payload_seg *s = &p->segs[i];
        if (s->vmaddr < p->virt_base || s->file_size > s->vmsize ||
            s->file_off > length || s->file_size > length - s->file_off ||
            s->vmsize > p->mem_size || s->vmaddr - p->virt_base > p->mem_size - s->vmsize)
            return 0;
        uintptr_t dst = p->phys_base + (s->vmaddr - p->virt_base);
        log[18] = i + 1;
        log[19] = 1;
        copy_bytes(dst, rd_start + s->file_off, s->file_size);
        log[19] = 2;
        zero_bytes(dst + s->file_size, s->vmsize - s->file_size);
        log[19] = 3;
        clean_bytes(dst, dst + s->vmsize);
        log[19] = 4;
    }
    log[10] = 4;
    uintptr_t adt_pa = kernel_end;
    uintptr_t ba_pa = align_page(adt_pa + p->adt_size);
    if (ba_pa + PAGE_SIZE > memory_end || ba_pa < adt_pa)
        return 0;
    copy_bytes(adt_pa, rd_start + p->adt_off, p->adt_size);
    zero_bytes(ba_pa, PAGE_SIZE);
    volatile struct boot_args *ba = (volatile struct boot_args *)ba_pa;
    ba->Revision = 2;
    ba->Version = 2;
    ba->virtBase = p->virt_base;
    ba->physBase = p->phys_base;
    ba->memSize = p->mem_size;
    ba->topOfKernelData = ba_pa + PAGE_SIZE;
    ba->deviceTreeP = p->virt_base + (adt_pa - p->phys_base);
    ba->deviceTreeLength = (uint32_t)p->adt_size;
    for (unsigned i = 0; i < BOOT_LINE_LENGTH; ++i)
        ba->CommandLine[i] = p->cmdline[i];
    uintptr_t ring = a3ram_window();
    log[40] = ring;
    log[41] = a3_rd32(ESS_PTR);
    if (ring) {
        unsigned len = 0;
        while (len < BOOT_LINE_LENGTH - 1 && ba->CommandLine[len])
            ++len;
        if (len + 24 < BOOT_LINE_LENGTH) {
            append_hex(ba->CommandLine, len, " a3ram=0x", ring);
            for (unsigned i = 0; i < 64; i += 8)
                *(volatile uint64_t *)(ring + i) = 0; /* stale header from an older run */
            clean_bytes(ring, ring + 64);
        } else {
            log[40] = 0;
        }
    }
    ba->memSizeActual = p->mem_size;
    clean_bytes(adt_pa, ba_pa + PAGE_SIZE);

    uintptr_t entry_pa = p->phys_base + (p->entry_va - p->virt_base);
    if (entry_pa >= kernel_end)
        return 0;
    log[15] = entry_pa;
    log[16] = p->nsegs;
    log[17] = ba_pa;
    log[10] = 5;
    /* Apple logo from power-on to the lock screen unless a3verbose=1 asks
     * for the loader/kernel text console (debugging an early hang). */
    int verbose = 0;
    for (unsigned i = 0; p->cmdline[i] && i + 11 <= BOOT_LINE_LENGTH; ++i) {
        const char *k = "a3verbose=1";
        unsigned j = 0;
        while (k[j] && p->cmdline[i + j] == k[j]) ++j;
        if (!k[j] && (i == 0 || p->cmdline[i - 1] == ' ')) verbose = 1;
    }
    log[25] = verbose;
    log[77] = (int64_t)a3_display_console_start(log, !verbose);
    clean_bytes(LOG_BASE, LOG_BASE + PAGE_SIZE);
    __asm__ volatile("ic iallu; dsb sy; isb" : : : "memory");
    return entry_pa;
}
