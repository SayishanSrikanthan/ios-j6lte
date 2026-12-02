# J6LTE patch series

Patches are applied by the build workflow in filename order. The J6 kernel is
**not** a new patch series from scratch: it reuses the donor series and adds one
board-target patch at the end.

## Ordering

| Range | Origin | Role |
| --- | --- | --- |
| `0001`–`0081` | ios-sweet | XNU 8796 base, open-source asm/pmap, HFS+, AMFI, HID, IOSurface, console/crash, iPhone identity |
| `0082`–`0128` | a5xelte | 4 KiB entry/user VA, ARMv8-A board, GICv2, A53 codegen/timer, eMMC GPT root, DECON console, diagnostics |
| `0200`–`0345` | herolte | Samsung boot flow, mature launchd→SpringBoard userland, display/Wi-Fi/GPU work |
| `0400` | **this port** | `J6LTE` machine config, pexpert header overrides, build plumbing, private config placeholder |
| `0401` | **this port** | Disables the A5-specific GPIO-key and ZT7538 touch probes when `J6LTE` is selected, so no Exynos 7580 addresses are touched on the J6 |
| `0402` | **this port** | Inert stubs for S7/Note FE GPU helpers referenced unconditionally by `SweetFramebuffer.cpp` (not built for the J6's Mali-T830) |

`0400` deliberately defines both `ARM64_BOARD_CONFIG_A5XELTE` and
`ARM64_BOARD_CONFIG_J6LTE`, so the Exynos hardware code from `0082`–`0128`
compiles for the J6. J6-specific register values are injected into the
`A5XELTE.h` hunk of `0400` by the CI workflow (see `xnu-j6lte.yml`), from values
measured on the phone with `tools/j6lte-preflight.py`. The committed patch has
a marker comment in place of those defines; a build with the marker still in
place will not have valid hardware values.

## What `0400` does not do

It does **not** enable any J6 hardware driver by itself. The following remain
explicit bring-up steps (see `docs/j6lte-migration-map.md`):

* GICv2 register overrides (`0x104E1000`/`0x104E2000`) in the ADT, not a patch.
* eMMC root with the J6's `0x13540000` window and paired 32-bit FIFO reads.
* DECON framebuffer service using the generated `J6LTE_FB_*` values.
* Touch controller, battery/fuel gauge, buttons, Mali-T830, Wi-Fi, audio.
* Guard extensions for hardware patches: add `J6LTE` alongside `A5XELTE` /
  `HEROLTE` in `bsd/conf/Makefile.template`, `libkern/conf/Makefile.template`,
  `iokit/Kernel/arm/SweetFramebuffer.cpp`, `iokit/bsddev/IOKitBSDInit.cpp`,
  `osfmk/arm64/start.s`, `osfmk/arm64/sweet_early.c`,
  `osfmk/console/serial_console.c`, `bsd/dev/a5xelte_emmc.c` and the workflow,
  one subsystem at a time, with device evidence for each.

Do not apply a hardware patch with an unverified address. That is how a phone
gets bricked.

## Validation

`python3 tools/test_j6lte_patch.py` checks that `0400` applies cleanly to a
reconstruction of the post-`0200` context. It does not compile the kernel; that
requires the macOS CI workflow.
