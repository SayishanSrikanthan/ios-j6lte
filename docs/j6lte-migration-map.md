# Donor → J6LTE migration map

This is a work queue, not a claim that any row is done. "Reuse" means the code
is available in this repository; it still needs the J6 values and a build.

| Donor component | J6 plan | State |
| --- | --- | --- |
| `xnu/patches/0001`–`0081` (ios-sweet base) | Apply unchanged; contains the iOS 16 userland enables, AMFI/sandbox relaxations, HID, IOSurface, console and HFS work | present |
| `0082`–`0084` 4 KiB entry / user VA | Apply; J6 is Cortex-A53 with 4 KiB pages | present |
| `0085` board target | Replaced by `0400-j6lte-board-target.patch` (`J6LTE`) | present |
| `0086` GICv2 platform | Reuse; replace GICD/GICC with `0x104E1000`/`0x104E2000` | needs J6 edit |
| `0089`–`0097` DECON console, 39-bit VA, A53 codegen, no PAN, LL/SC commpage, zone sizing | Reuse as-is (same A53 class as a5xelte) | present |
| `0099`–`0100` architected timer / counter epoch | Reuse; 26 MHz, virtual INTID 27 | present |
| `0101` CPU identity | Reuse; J6 has two A53 clusters of four | present |
| `0102`–`0103` built-in pthread / RAM disk root | Reuse | present |
| `0104` eMMC GPT probe | Reuse with `0x13540000` and paired 32-bit FIFO reads | present |
| `0105` unsealed root | Reuse | present |
| `0108` eMMC writes | Reuse only after GPT range checks and explicit approval | present |
| `0109` DECON→IOSurface bridge | Reuse with the J6 framebuffer from `j6lte_config.h` | needs J6 values |
| `0110`–`0111` persistent log / crash diagnostics | Reuse, log target partition must be chosen from J6 GPT | pending |
| `0112`–`0116` SMP experiments (in `patches-pending/`) | Consider after single-core stability; J6 has 8 cores | not selected |
| `0200`–`0209` herolte board/userland base | Reuse for the mature launchd→SpringBoard path; guards extended to `J6LTE` where needed | present |
| `0218` eight cores, `0219` cluster timer | Reuse only after 1-core and 4-core stability | later |
| `0220`–`0221` battery/power key | Needs the J6 PMIC/fuel-gauge probe | later |
| `0222`, `0236`, `0291`–`0298`, `0321`–`0322` display scaling/timing | Reuse idea; J6 panel is 720×1480, not 1440×2560 | needs J6 values |
| `0225`–`0264`, `0307` Mali-T880 GPU service | Do **not** reuse directly: J6 has Mali-T830 MP1 | later, new driver |
| `0304`–`0315` BCM4359 Wi-Fi over PCIe | Do **not** reuse: J6 Wi-Fi is an SDIO/eMMC-adjacent combo chip; identify first | later |
| `0340`–`0345` MFC/haptics/touch upgrades | Reuse the concepts; J6 register addresses differ | later |
| `shim/mmu.c` (ios-sweet, 16 KiB) | Replaced by `shim/j6lte/` (4 KiB, from a5xelte) | present |
| `shim/herolte/` UFS + two-bank loader | Not used: J6 is eMMC with 3 GB in one/two banks | — |
| `tools/mkadt.py` (sweet) | Replaced by `tools/mkadt_j6lte.py` | present |
| `tools/mkiosroot.sh`, `sweet-root-tweaks.py` | Reuse; size the root to the J6 partition, not 16 GiB | present |
| `tools/mkpayload.py` | Reuse with J6 boot args (`rd=emmcroot0`, no `sweetfb_*`, no `cpus=6` initially) | present |
| Xiaomi `fastboot boot` flow | Replaced by Samsung BOOT/DTBH packing (`j6lte-pack-boot.py`, `a5xelte-pack-probe.py`) | present |

## Guard checklist for the next patch

When a hardware driver is enabled for J6, add `J6LTE` to the relevant guard
alongside `A5XELTE` / `HEROLTE` in these files (this is deliberately not done
blindly in `0400`, because enabling a wrong-address driver is how phones get
bricked):

* `bsd/conf/Makefile.template`, `libkern/conf/Makefile.template`
* `iokit/Kernel/arm/SweetFramebuffer.cpp`
* `iokit/bsddev/IOKitBSDInit.cpp`
* `osfmk/arm64/start.s`, `osfmk/arm64/sweet_early.c`
* `osfmk/console/serial_console.c`, `bsd/dev/a5xelte_emmc.c`
* `.github/workflows/xnu.yml` (firehose flags and the LSE scan condition)
