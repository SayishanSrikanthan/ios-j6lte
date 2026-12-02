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

## Phase 0 — host preparation (no device write)

| # | Step | Expected evidence | Status |
| --- | --- | --- | --- |
| 0.1 | Back up EFS, modem, persist, BOOT, RECOVERY, vbmeta | hashes + private path | pending |
| 0.2 | Extract stock BOOT/DTBH; run `j6lte-preflight.py --report` | report with this phone's DTB values | pending |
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
