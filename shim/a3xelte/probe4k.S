/* SPDX-License-Identifier: GPL-2.0-only
 * Samsung a3xelte (SM-A310F) entry probe, milestone A1. Derived from
 * shim/a5xelte/probe4k.S (A5 port). Not device tested on the SM-A310F.
 *
 * Entry: legacy arm64 Image header (text_offset 0x205000, the address S-Boot
 * really uses on this phone). The assembly only checks that the current EL
 * runs with its MMU off (so physical register addresses are valid), sets a
 * stack inside this Image and calls a3_probe() in a3_probe.c, which arms the
 * watchdog first and then records everything in the log page 0x469ff000.
 * If the MMU is on, nothing is touched and the CPU waits; recover with a
 * forced reboot (Vol Down + Power ~10 s), docs/a3xelte-recovery.md R1.
 */
.section .text.head, "ax"
.global _start
_start:
    b entry
    .long 0
    .quad 0x205000           /* Samsung legacy Image text_offset */
    .quad 0                  /* legacy image_size, as in the A5 wrapper */
    .quad 0
    .quad 0, 0, 0
    .byte 0x41, 0x52, 0x4d, 0x64
    .long 0

entry:
    msr daifset, #15
    mov x19, x0              /* FDT from S-Boot */
    mov x20, x1
    mov x21, x2
    mov x22, x3
    mrs x9, CurrentEL
    lsr x9, x9, #2
    and x9, x9, #3
    cmp x9, #1
    b.eq el1
    cmp x9, #2
    b.eq el2
    cmp x9, #3
    b.eq el3
    b halt                   /* EL0 cannot happen; do nothing */
el1:
    mrs x10, sctlr_el1
    b check_mmu
el2:
    mrs x10, sctlr_el2
    b check_mmu
el3:
    mrs x10, sctlr_el3
check_mmu:
    tbnz x10, #0, halt       /* MMU on: physical addresses not trusted */
    adr x11, a3_probe_stack_top
    mov sp, x11
    mov x0, x19
    mov x1, x20
    mov x2, x21
    mov x3, x22
    mov x4, x9
    mov x5, x10
    bl a3_probe              /* does not return */
halt:
    wfe
    b halt

.section .data, "aw"
.balign 16
a3_probe_stack:
    .space 8192
a3_probe_stack_top:
/* Table names are the ones shim/a5xelte/mmu4k.c expects. */
.global a5_l1
.balign 4096
a5_l1:
    .space 4096
.global a5_l2
.balign 4096
a5_l2:
    .space 4096
.global a5_l3
.balign 4096
a5_l3:
    .space 4096
