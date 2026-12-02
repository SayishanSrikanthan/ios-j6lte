# J6LTE hardware map

Values below are **not device-verified under XNU**. "DT" means the value comes
from Samsung's downstream `arch/arm64/boot/dts/exynos7870.dtsi` (or a board DTS
that includes it); "public" means a published specification. Anything marked
**UNKNOWN** must be read from the J6's own BOOT DTB with `j6lte-preflight.py`
before use. Do not copy a donor phone's value into an ADT or header.

## SoC and board

| Item | Value | Source |
| --- | --- | --- |
| Board | `samsung,j6lte`; target **SM-J600G/DS** (dual SIM), sibling SM-J600FN | public |
| SoC compatible | `samsung,exynos7870`, `samsung,armv8` | DT |
| CPU | 8× `arm,cortex-a53`, cluster0 MPIDR `0..3`, cluster1 `0x100..0x103` | DT |
| Boot cluster | cluster1 (`0x100..0x103`) in the downstream DTS; **confirm in live DTB** | DT |
| CPU enable method | PSCI via `smc`; `cpu_on=0xC4000003`, `cpu_off=0x84000002` | DT |
| Max CPU frequency | 1.6 GHz (2.002 GHz entries exist in the DVFS table but are not the J6 limit) | public/DT |
| Memory type | LPDDR3-933 | public |
| Translation granule | 4 KiB; donor's 16 KiB `SWEET` config is incompatible | donor evidence |
| Pointer auth / LSE | none; build with `-mcpu=cortex-a53 -march=armv8-a+crypto` | donor evidence |
| Storage | eMMC 5.1, 32 GB | public |
| Display | 720×1480 Super AMOLED, 18.5:9 | public |

## MMIO (absolute physical addresses)

| Block | Base / registers | Notes | Source |
| --- | --- | --- | --- |
| GIC-400 (GICv2) | node `interrupt-controller@104E0000`; GICD `0x104E1000` (0x1000), GICC `0x104E2000` (0x1000), GICH `0x104E4000` (0x2000), GICV `0x104E6000` (0x2000) | `arm,cortex-a15-gic`; timer PPIs 13/14/11/10 | DT |
| Generic timer | `clock-frequency = 26000000`; virtual timer PPI 11 → INTID **27** | matches a5xelte/herolte virtual-timer-intid | DT |
| PMU / system controller | `0x10480000` (0x10000) | reset/power control | DT |
| Chip ID | `0x10100000` (0x100) | | DT |
| Watchdog | `0x10170000` (0x100), SPI 100 | disable during trials | DT |
| Clock controller | `0x10460000` (0x1000) | | DT |
| DW eMMC (mmc0) | `0x13540000` (0x2000), SPI 245 | same MMIO as a5xelte; FIFO needs paired 32-bit reads | DT |
| DW eMMC (mmc1/mmc2) | `0x13550000`, `0x13560000` | likely SDIO/WLAN — confirm | DT |
| Mali-T830 | `0x11400000` (0x5000), JOB/MMU/GPU SPIs 282/283/281 | GPU bring-up only after console/root | DT |
| DECON | `0x14830000` (0x8000), SPIs 201/202/203/360 | DECON_F handoff buffer is **UNKNOWN** | DT |
| DSIM | `0x14800000` (0x100), SPI 207 | 4 data lanes | DT |
| LPASS | `0x148F0000` (0x1040) | audio | DT |
| I2S0 / I2S1 | `0x148A0000`, `0x148B0000` | speaker path candidate | DT |
| PWM | `0x13970000` (0x100) | backlight/vibrator | DT |
| Touch I²C (`I2C_TSP`) | `0x13840000` (0x100), SPI 425 | touch controller model/address **UNKNOWN** | DT |
| Fuel-gauge I²C | `0x13830000` (0x100), SPI 424 | | DT |
| USB2 controller | `0x13600000` (0x10000), SPI 230 | | DT |
| MFC | `0x12C30000` (0x10000), SPI 354 | video decode, later | DT |

## Values that must come from the live DTB

* **Physical DRAM ranges and holes.** The boot.img DTB is stale. On the
  measured SM-J600G the live DT has `0x40000000`+`0x3d800000` and
  `0x80000000`+`0x80000000` (~3 GiB). CMA reservations in dmesg occupy roughly
  `0x80000000`..`0x89800000`; an isolated XNU window of `0x90000000`+`0x20000000`
  was chosen. Re-check against your own phone before booting a kernel.
* **Framebuffer physical base, width, height and stride.** The stock kernel
  command line contains `s3cfb.bootloaderfb=0x67000000`; sysfs reports
  720x1480, stride 2880, virtual 720x2960. These values are in the private
  `j6lte_config.h`; no framebuffer node exists in the stock DTB.
* **initrd range.** The bootloader patches it to `0x43000000`..`0x43ab8054`,
  not the `0x11000000` in the BOOT header. Use `tools/j6lte-read-live-dt.py`
  to confirm on your device.
* **initrd / payload range.** `chosen:linux,initrd-start/end` in the stock BOOT
  DTB tells the loader where the `SWEETXNU` payload sits.
* **Partition numbers and sizes.** Read GPT CRCs and ranges; the J6's USERDATA
  is not the A5's p23 and the iOS root budget must be checked, not assumed.
* **Touch controller.** J3 used a TD4100 (RMI over I²C), S7 a Sec touch IC,
  sweet a Goodix GT9896. Identify the J6 part from the DTB and VENDOR blobs.

## ADT notes

`tools/mkadt_j6lte.py` uses `arm-io` ranges base `0x10000000` with child
registers relative to it, like the a5xelte builder:

* GICD: `0x004E1000`, GICC: `0x004E2000` (J6-specific — a5xelte used `0x0C01000`).
* Mali: `0x01400000`.
* eMMC node keeps the absolute `0x13540000` window. The node is named
  `a5xelte-emmc` because `bsd/dev/a5xelte_emmc.c` looks it up by that name;
  likewise the console framebuffer node is `a5xelte-fbcon`. These are driver
  interface names, not claims that the J6 has A5 hardware.
* `virtual-timer-intid = 27`, CPU `timebase-frequency = 26000000`.
* The A5 GPIO/touch probes are disabled for `J6LTE` by patch `0401` until the
  J6 touch controller is identified from its own DTB.
* The iOS identity stays iPhone X (`D22AP` / `iPhone10,3`) so the stock 16.7.16
  userland matches; the panel presented to UIKit still needs a size decision
  (720×1480 native vs a scaled iPhone canvas).
