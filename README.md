# iOS 16 bring-up on the Samsung Galaxy J6 (SM-J600G/DS / `j6lte`)

> **STATUS: PRE-BOOT BRING-UP SCAFFOLD. This is NOT a working iOS ROM and no
> device boot is claimed.** It collects the donor work, the J6 board
> configuration, the build/test plumbing and a staged evidence plan. Every
> hardware address not sourced from Samsung's device tree is marked as a
> placeholder and must be replaced with a value read from *your* phone before
> any kernel is built or flashed.

Apple's open-source **XNU 8796** (the iOS 16 generation) plus the unmodified
**iPhone X iOS 16.7.16 (20H392)** userland is the goal. The J6 is an Exynos 7870
phone with 8× Cortex-A53, 4 KiB translation granules, eMMC 5.1 and no 16 KiB
page support, so it cannot use the Xiaomi donor's 16 KiB `SWEET` kernel as-is.
This repository follows the Samsung/Exynos path instead.

## Device

| Item | Value |
| --- | --- |
| Model | Galaxy J6, **SM-J600G/DS** (dual SIM — the target device); board codename `j6lte`. The single-SIM SM-J600FN is a sibling on the same board. |
| SoC | Exynos 7870 Octa (14 nm) |
| CPU | 8× Cortex-A53 @ up to 1.6 GHz, two clusters of four (MPIDR `0..3`, `0x100..0x103`) |
| ISA | ARMv8-A, **4 KiB pages**, no pointer authentication, no LSE atomics |
| GPU | ARM Mali-T830 MP1 @ 700 MHz |
| RAM | LPDDR3-933; 2/3 GB with 32 GB eMMC or 4 GB with 64 GB — confirm your variant on device |
| Storage | 32 GB eMMC 5.1 |
| Display | 5.6" Super AMOLED, 720×1480, 18.5:9 |
| Other | Rear fingerprint, 13 MP / 8 MP cameras, 3000 mAh battery |

## Where this came from

| Donor | What is reused |
| --- | --- |
| [`dipa-studio/ios-sweet`](https://github.com/dipa-studio/ios-sweet) | XNU 8796 patch base `0001`–`0081`, iOS root builder (`mkiosroot.sh`, `sweet-root-tweaks.py`), ADT/payload packers, HID/IOSurface/AMFI enables, console/crash tooling |
| [`imusingwinxp-ops/j3y17lte-xnu`](https://github.com/imusingwinxp-ops/j3y17lte-xnu) | Low-end Exynos A53 path: 4 KiB entry, Cortex-A53 codegen/no-LSE, GICv2, eMMC GPT root, two-bank RAM, touch/input, early screen diagnostics |
| [`wardevsa/ios-a5xelte` `herolte`](https://github.com/wardevsa/ios-a5xelte/tree/herolte) | Samsung BOOT/DTBH boot flow, Exynos 7580 4 KiB shim, `A5XELTE` board config, eMMC driver, DECON display bridge, and the full iOS userland bring-up |

The J6 is architecturally closest to the Exynos 7580 (A5 2016) and Exynos 7570
(J3 2017) ports: same homogeneous A53 CPU topology, eMMC, GICv2, 26 MHz generic
timer and 4 KiB pages. The S7 `herolte` work supplies the mature userland path.
`MACHINE_CONFIG=J6LTE` deliberately compiles the `A5XELTE` config flags too, so
the Exynos hardware code is reused; J6-specific values override it.

## What is present

* `tools/mkadt_j6lte.py` — entry-only / optional userland ADT for the J6, using
  register addresses from Samsung's `exynos7870.dtsi`.
* `tools/j6lte-preflight.py` — FDT reader that reports the phone's real memory,
  initrd range, GIC, CPU topology, timer and display nodes, and can emit the
  private `j6lte_config.h` the kernel build requires.
* `xnu/patches/0400-j6lte-board-target.patch` — the `J6LTE` machine config,
  pexpert header overrides and build plumbing. The CI workflow injects the
  device-specific values directly into this patch (no generated header is
  needed); `0401-j6lte-disable-a5-input.patch` keeps the Exynos 7580 GPIO/touch
  probes off the J6.
* `shim/j6lte/` — the 4 KiB Samsung loader, copied from `shim/a5xelte/`.
* `docs/` — hardware map, donor migration map, staged bring-up plan and HOWTO.
* `J6LTE_PROGRESS.md` — the evidence ledger. **Nothing there is a device result
  yet.**

## Quick start (host only, nothing flashed)

```sh
python3 tools/j6lte-preflight.py --self-test
python3 tools/j6lte-preflight.py dtb/boot.img --report docs/j6lte-hardware-report.txt
python3 tools/j6lte-preflight.py dtb/boot.img --emit-config   # private, gitignored
python3 tools/mkadt_j6lte.py shim/out/j6lte.adt --dram-base ... --dram-size ...
python3 tools/test_all_j6lte.py          # offline checks; no device needed
```

See [`docs/j6lte-bringup.md`](docs/j6lte-bringup.md) for the staged plan and
[`docs/j6lte-howto.md`](docs/j6lte-howto.md) for build/flash instructions.

## Safety

Read [`AGENTS.md`](AGENTS.md) before touching a phone. In short: only the BOOT
partition is written during trials; EFS (IMEI), RECOVERY, bootloader, modem and
persist are never touched; any write to USERDATA/SYSTEM needs explicit
confirmation; keep stock backups and all Apple firmware off Git.

## Legal

This project is unaffiliated with Apple and Samsung. Apple, iOS, XNU, Darwin,
iPhone, Samsung and Galaxy are trademarks of their respective owners. Original
Apple source remains under its own licence (APSL). This repository contains no
IPSW, firmware, keys or other copyrighted Apple/Samsung binaries; you supply
your own IPSW and build the iOS root privately. Everything is provided as-is,
without warranty.
