/* SPDX-License-Identifier: GPL-2.0-only
 * Minimal Samsung EL1/MMU-off loader for mkpayload.py version 1.
 * Initial scope: single CPU, 4 KiB XNU, 512 MiB isolated RAM window.
 */
#include <stdint.h>
#include "../fdt.h"
#include "display_console.h"

/* J6LTE values from the live DT and the generated config: reserved marker
 * page, and the isolated 512 MiB XNU window above the CMA reservations. */
#define LOG_BASE 0x46f9f000UL
#define RAM_BASE 0x90000000UL
#define RAM_END  0xb0000000UL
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
    volatile uint8_t *d = (volatile uint8_t *)dst;
    for (uint64_t i = 0; i < size; ++i)
        d[i] = 0;
}

static void copy_bytes(uintptr_t dst, uintptr_t src, uint64_t size)
{
    volatile uint8_t *d = (volatile uint8_t *)dst;
    volatile const uint8_t *s = (volatile const uint8_t *)src;
    for (uint64_t i = 0; i < size; ++i)
        d[i] = s[i];
}

static void clean_bytes(uintptr_t start, uintptr_t end)
{
    uint64_t ctr;
    __asm__ volatile("mrs %0, CTR_EL0" : "=r" (ctr));
    uintptr_t line = 4UL << ((ctr >> 16) & 0xf);
    for (uintptr_t p = start & ~(line - 1); p < end; p += line)
        __asm__ volatile("dc cvac, %0" : : "r" (p) : "memory");
    __asm__ volatile("dsb sy" : : : "memory");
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
uintptr_t a5_prepare_xnu(uintptr_t fdt, volatile uint64_t *log, uintptr_t image_base)
{
    /* Draw early diagnostics on the bootloader-owned framebuffer so the
     * screen reports how far the loader got even if XNU later hangs. */
    a5_display_console_start(log);

    /* Very visible color cycling - multiple full-screen color cycles with long pauses.
     * This ensures the user can see the loader is alive even if panel timing is off. */
    volatile uint32_t *fb = (volatile uint32_t *)(uintptr_t)FB_BASE;
    for (int cycle = 0; cycle < 5; ++cycle) {
        uint32_t colors[3] = {0xff0000ffU, 0xff00ff00U, 0xffff0000U};
        for (int c = 0; c < 3; ++c) {
            for (unsigned y = 0; y < FB_HEIGHT; ++y) {
                for (unsigned x = 0; x < FB_WIDTH; ++x)
                    fb[y * FB_STRIDE/4 + x] = colors[c];
            }
            clean_fb();
            for (volatile int i = 0; i < 8000000; ++i) __asm__ volatile("" ::: "memory");
        }
    }

    uint64_t rd_start, rd_end;
    int appended = 0;
    log[10] = (uint64_t)-1;
    /* Prefer a payload appended to this Image: the J6 S-Boot rejects a
     * 16 MiB ramdisk ("invalid RAMDISK LENGTH"). Fall back to the FDT's
     * initrd range for a payload placed in the ramdisk slot. */
    extern char _start[], _image_end[];
    uint64_t image_size = *(volatile uint64_t *)(image_base + 16);
    rd_start = image_base + ((uintptr_t)_image_end - (uintptr_t)_start);
    rd_end = image_base + image_size;
    if (rd_end > rd_start && magic_ok((const char *)rd_start) && rd_end <= RAM_BASE)
        appended = 1;
    if (!appended && (!fdt || (fdt & 7) ||
        !fdt_chosen_u64(fdt, "linux,initrd-start", &rd_start) ||
        !fdt_chosen_u64(fdt, "linux,initrd-end", &rd_end) ||
        rd_start < 0x40000000ULL || rd_end > RAM_END || rd_end <= rd_start))
        return 0;
    log[11] = rd_start;
    log[12] = rd_end;
    log[15] = (uint64_t)appended;   /* 1 = payload appended to Image */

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
        copy_bytes(dst, rd_start + s->file_off, s->file_size);
        zero_bytes(dst + s->file_size, s->vmsize - s->file_size);
        clean_bytes(dst, dst + s->vmsize);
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
    ba->memSizeActual = p->mem_size;
    clean_bytes(adt_pa, ba_pa + PAGE_SIZE);

    uintptr_t entry_pa = p->phys_base + (p->entry_va - p->virt_base);
    if (entry_pa >= kernel_end)
        return 0;
    log[15] = entry_pa;
    log[16] = p->nsegs;
    log[17] = ba_pa;
    log[10] = 5;
    log[77] = (int64_t)a5_display_console_start(log);
    clean_bytes(LOG_BASE, LOG_BASE + PAGE_SIZE);
    __asm__ volatile("ic iallu; dsb sy; isb" : : : "memory");
    return entry_pa;
}
