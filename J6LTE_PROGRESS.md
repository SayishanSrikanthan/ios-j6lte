# J6LTE evidence ledger

Rules for this file: a row becomes "done" only with a dated observation and an
artifact/hash or a phone photo. Build success is not a boot; a kernel marker is
not a userland; a process name in a log is not a drawn frame.

Device: **SM-J600G/DS** (`j6lte`, Exynos 7870, dual SIM). RAM/storage variant: ______________ (confirm on device). Owner: ______________.
Bootloader state: **unlocked** (`ro.boot.flash.locked=0`, verified 2026-12-01). Stock BOOT hash: ______________.
EFS/TWRP backup location (off phone, private): ______________.

### Device evidence, 2026-12-01 (read-only ADB, stock firmware)

| Item | Observation |
| --- | --- |
| `ro.product.model` / `device` / `board` | `SM-J600G` / `j6lte` / `exynos7870` |
| Firmware | Android 10, `QP1A.190711.020.J600GDXSACVB1`; bootloader `J600GDXSACVB1` |
| ADB identity | `uid=2000(shell)`; `su` absent; `adb root` refused (production build) |
| Block device access | `/dev/block/mmcblk0p10` is `brw------- root root`; `dd` from BOOT → **Permission denied** |
| Partition map (`/dev/block/by-name`) | BOOT=p10, RECOVERY=p11, EFS=p3, CPEFS=p4, m9kefs1-3=p5-7, NAD_REFER=p8, PARAM=p9, DTBO=p12, RADIO=p13, PERSISTENT=p14, MISC=p15, STEADY=p16, RESERVED2=p17, SYSTEM=p18, VENDOR=p19, ODM=p20, CACHE=p21, HIDDEN=p22, OMR=p23, CP_DEBUG=p24, NAD_FW=p25, USERDATA=p26 |
| Filesystem sizes (`df`) | SYSTEM 3.6 G (98% full), USERDATA 24 G (997 M used), CACHE 291 M |
| Consequence | Boot.img/DTB cannot be read from stock Android; rooted recovery is required. USERDATA is large enough for a staged iOS root. |

### Recovery evidence, 2026-12-01 (root ADB in TWRP)

| Item | Observation |
| --- | --- |
| adb identity in recovery | `uid=0(root)`, context `u:r:su:s0`; `/dev/block/by-name` is at `/dev/block/platform/13540000.dwmmc0/by-name` |
| Partition sizes (`/proc/partitions`, 1 KiB blocks) | BOOT=p10 32768 (32 MiB), RECOVERY=p11 38912, EFS=p3 20480, SYSTEM=p18 3891200, USERDATA=p26 25288704 (~24 GiB) |
| Backups pulled | EFS, CPEFS, CP_DEBUG, DTBO, BOOT, RECOVERY, MISC, NAD_FW, NAD_REFER, OMR, PARAM, PERSISTENT, m9kefs1-3 — `backup/*.img`, hashes printed by `tools/j6lte-pull-partitions.py` |
| Stock BOOT hash | `9405987cd6a8d32ed3757c12da5c0009fb24d8703b4be93d89f410681979c542` |
| Boot header | page 2048, kernel 18,086,936 B @ `0x10008000`, ramdisk 873,554 B @ `0x11000000`, tags `0x10000100`, DT 251,904 B |
| DTBH | version 2, chip 7870, platform `0x50a6`, subtype `0x217584da`, hw_rev `0..1`, FDT at `0x800`, size `0x1e800` |
| DTB model | `Samsung J6 LTE OPEN rev00 board based on Exynos7870` |
| Memory nodes | `0x40000000..0x7d800000` (~988 MiB) and `0x80000000..0xc0000000` (1 GiB) → **2 GB RAM variant** |
| GIC/timer/CPUs | GICD `0x104E1000`, GICC `0x104E2000`; timer 26 MHz, virtual PPI 11; 8 A53, MPIDR `0..3` and `0x100..0x103` |
| Storage/display MMIO | dwmmc0 `0x13540000`, Mali `0x11400000`, DECON `0x14830000`, DSIM `0x14800000` |
| Gaps | no `simple-framebuffer` node and no reserved-memory entries in the stock DTB |

### Live-DT / kernel-cmdline evidence, 2026-12-01

| Item | Observation |
| --- | --- |
| Live DTB model | `Samsung J6 LTE OPEN rev03 ...` (rev00 in the boot.img DTB — bootloader patches it) |
| Live RAM | `0x40000000` + `0x3d800000` (~988 MiB) and `0x80000000` + `0x80000000` (2 GiB) → ~3 GiB total; `androidboot.dram_info=...,3G` |
| Live initrd | `chosen:linux,initrd-start=0x43000000`, end `0x43ab8054` (size `0xab8054`) — differs from the boot header's `0x11000000` |
| Framebuffer | kernel cmdline `s3cfb.bootloaderfb=0x67000000`; fb sysfs: 720x1480, stride 2880, virtual 720x2960 |
| Chosen XNU window | `0x90000000` + `0x20000000` (512 MiB), above the CMA reservations seen in dmesg |
| Chosen marker PA | `0x46f9f000`, one page inside `auto_summary_log=0x10000@0x46f90000` (Android debug RAM, unused by XNU) |
| Private config | generated `pexpert/pexpert/arm64/j6lte_config.h` (gitignored) with all values above |

### Kernel build, 2026-12-02 — BUILD SUCCESS (not a boot)

CI run `46788911432` produced `kernel.development.j6lte`, SHA-256
`2dd7abe9ab50f6d6915b5cdccc53eeb5dbaabd9707899c45e336bba74eedb349` (17,163,240 bytes).
The only failing step was the LSE scan: its single hit was `ldumaxah` inside
`K256`, a SHA-256 constant table, confirmed by parsing the Mach-O symbol table
(`tools/j6lte-find-symbol.py`). The workflow scanner was fixed to ignore K256 as
the donor does. This is a **compile/link result only** — no kernel has booted.

Green confirmation run `46791341153` (all steps ✓, including the LSE check)
produced `kernel.development.j6lte` SHA-256
`b876f52b9c2857b1ab8a75d4cad0f69ac03a94c5667817b1ca66d81c5d170156`
(17,163,240 bytes). Build hashes differ between runs (timestamps), so verify
the artifact you actually flash.

### Candidates packed (host-only, 2026-12-02)

Loader build CI run `46794358921`: `probe4k-Image` sha256
`deac99548d2eb10cf6d77d3a47265ae7acb2ceda74a41a8ee6aa0329f8b1c040`,
`xnu-boot-Image` sha256 `11bd80c471fd02247fe1813320e2dc779a4c834dddda46888717cb4b5a34ef39`.

Packed from the real `backup/BOOT.img` (both keep the stock DTBH):

| Candidate | Size | SHA-256 | Purpose |
| --- | --- | --- | --- |
| `out/probe-candidate.img` | 1,148,944 | `af115a33791a7e41a055dfede1acaa9764de6404e606b248d002a9d64d62923b` | Safer first trial: 4 KiB MMU probe, requests TWRP reboot |
| `out/boot-candidate.img` | 16,832,528 | `5b3202278f184b5ec5e6ba2d4e4f9a4183b8ec9e79da93d3ba4fe6c32cd086dc` | XNU loader + entry ADT + kernel payload |

### Next gate before any BOOT write

Writing BOOT p10 is destructive and needs explicit user approval; the stock
image is backed up in `backup/BOOT.img`
(sha256 `9405987cd6a8d32ed3757c12da5c0009fb24d8703b4be93d89f410681979c542`).
Recommended first step is the probe candidate, then read the ramoops/TWRP log.

### Probe trial, 2026-12-02 — inconclusive

`probe-candidate.img` was written to BOOT p10 after readback verification. On
reboot the phone stuck on the Samsung logo and did not return on ADB or
fastboot; the user forced TWRP with Power+Volume Up. Recovery logs
(`/proc/last_kmsg`, `/sys/fs/pstore/pmsg-ramoops-0`) contain **no `A5XNU001`
marker**: the probe writes to `0x469ff000`, outside this phone's ramoops
(`0x46e00000` + 0x200000), and its Exynos7580 PMU reset sequence does not apply
to the J6. No diagnostic was lost from the phone's data — only BOOT was
overwritten, and the stock image remains in `backup/BOOT.img`.

Next trial should be the XNU loader candidate, with the user observing the
screen (as the donor projects do with phone photos), then forcing recovery.

### XNU trial 1, 2026-12-02 — blocked by S-Boot

Writing `boot-candidate.img` passed readback verification, but S-Boot displayed
**"could not do normal boot. invalid RAMDISK LENGTH!"**: our 16.5 MB XNU payload
was placed in the ramdisk slot. The user recovered to TWRP.

Fix: the loader now accepts a payload **appended to the kernel Image** (as in
the herolte port), the stock ramdisk is restored, and the J6 RAM window
(`0x90000000`..`0xb0000000`), marker page (`0x46f9f000`) and panel geometry
(720x1480, stride 2880) were corrected in `shim/j6lte/`. CI run `46796973096`
built the new loader. Repacked candidate:

| Candidate | Size | SHA-256 |
| --- | --- | --- |
| `out/boot-candidate2.img` | 17,709,072 | `988b7dd39d45a5abd4283bf5125a6f924a4f731fb4699991a3a0af62dd1728fd` |

It keeps the stock ramdisk (873,554 B) and appends the payload to the kernel
slot. Not yet written to BOOT.

### Diagnostic trial, 2026-12-02 — no visible output

`boot-candidate3.img` (sha256 `6ca48487…`) written and readback-verified. Screen
showed only the Samsung logo; no diagnostic text/colors from the loader's
framebuffer console. Phone did not return on ADB; user forced TWRP. Recovery
logs contain no `A5XELTE`/`DECON`/`XNU` markers — the loader's framebuffer
console may not be reaching the panel, or the panel parameters (DSI
column/page commands, window sizes) are still incorrect for the J6's
720x1480 panel. The log buffer at `0x46f9f000` is inaccessible without
`/dev/mem`.

Next step: add longer delays and more visible diagnostics (colored full-screen
bars before/after each loader stage) so the user can see progress on the
panel. Consider also verifying the DSI column/page commands and window
configuration against the J6 panel's timing.

### Diagnostic trial 2, 2026-12-02 — no visible color bars

`boot-candidate4.img` (sha256 `6ca48487…`, same kernel, rebuilt loader with
full-screen color-bar pause) written and readback-verified. Screen showed
only the Samsung logo; no color bars, no diagnostic text. Phone stuck on
logo; user forced TWRP. No diagnostic markers in `last_kmsg`/`pstore`.

This suggests either:
1. The framebuffer base/stride/geometry is still wrong for the J6 panel
2. The DECON/DSI handoff sequence isn't matching the J6's panel timing
3. The loader's display init is failing silently

Next iteration: add even more visible pauses (longer delays, multiple
color-bar cycles), verify DSI column/page commands against J6 panel
specification (720x1480 MIPI DSI), and consider dumping DECON registers
from the stock kernel to confirm the panel parameters.

## Phase 0 — host preparation (no device write)

| # | Step | Expected evidence | Status |
| --- | --- | --- | --- |
| 0.1 | Back up EFS, modem, persist, BOOT, RECOVERY, vbmeta | hashes + private path | done 2026-12-01 (critical partitions in `backup/`; no `vbmeta` partition on this device) |
| 0.2 | Extract stock BOOT/DTBH; run `j6lte-preflight.py --report` | report with this phone's DTB values | done 2026-12-01 (`docs/j6lte-hardware-report.txt`) |
| 0.3 | Confirm 4 KiB granules (TGran4 present, TGran16 absent) | EL1 `ID_AA64MMFR0_EL1` capture | pending |
| 0.4 | Emit private `j6lte_config.h` | file outside Git | pending |
| 0.5 | Read GPT: partition numbers/sizes for BOOT, SYSTEM, USERDATA | sector ranges + CRCs | partial — names/paths and `df` sizes recorded 2026-12-01; sector ranges/CRCs still need rooted recovery |

## Phase 1 — entry

| # | Step | Expected evidence | Status |
| --- | --- | --- | --- |
| 1.1 | 4 KiB MMU probe in Samsung BOOT | ramoops/TWRP last_kmsg result code | pending |
| 1.2 | Loader reaches XNU physical entry | `J6XNU1` marker in reserved log RAM | pending |
| 1.3 | Early C/`kprintf` text on DECON scanout | photo of coloured rows + text | pending |
| 1.4 | GICv2 + 26 MHz timer stable | periodic console ticks, no panic | pending |

## Phase 2 — storage

| # | Step | Expected evidence | Status |
| --- | --- | --- | --- |
| 2.1 | Read GPT LBA1 from eMMC `0x13540000` | `GPT LBA1 OK`, entry count | pending |
| 2.2 | Mount read-only HFSX RAM disk | `hfs: mounted ...` | pending |
| 2.3 | Select a persistent root partition | GPT range + explicit user approval | pending |
| 2.4 | RW eMMC path | completed CMD24 + mount without panic | pending |

## Phase 3 — userland

| # | Step | Expected evidence | Status |
| --- | --- | --- | --- |
| 3.1 | `/sbin/launchd` exec | libignition message, PID 1 alive | pending |
| 3.2 | dyld shared cache accepted on 4 KiB | `mount-phase-1` passed | pending |
| 3.3 | daemons spawn without crash loop | log with backboardd/SpringBoard | pending |
| 3.4 | display service + first frame | `disp0` nub, frame-present event, photo | pending |
| 3.5 | touch + volume/power keys | HID event lines, photo of unlock | pending |

## Claim log

| Date | Claim | Evidence type | Artifact / hash | Verified by |
| --- | --- | --- | --- | --- |
| — | none yet | — | — | — |
