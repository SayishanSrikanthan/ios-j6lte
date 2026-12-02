# J6LTE HOWTO (host steps; flashing requires your explicit approval)

## 1. Requirements

* A **SM-J600G/DS** (dual SIM; the `j6lte` board) with an unlocked bootloader,
  a working TWRP/recovery, and a complete backup (EFS, modem, persist, BOOT,
  RECOVERY, vbmeta).
* A Linux host with Python 3, `aarch64-linux-gnu-gcc`, `mkbootimg`,
  `hfsprogs`/`apfs-fuse` and `img2simg`.
* A GitHub account to run the macOS kernel build, and your own legally obtained
  iPhone X iOS 16.7.16 (20H392) IPSW. No Apple binaries belong in this repo.
* macOS/Xcode with an expanded KDK if building locally (the donors used Xcode
  15/27 and `blacktop/darwin-xnu-build`).

## 2. Preflight (nothing flashed)

```sh
python3 tools/j6lte-preflight.py --self-test
python3 tools/j6lte-preflight.py backup/boot.img --report private/hardware-report.txt
python3 tools/j6lte-preflight.py backup/boot.img --emit-config
```

`--emit-config` writes `pexpert/pexpert/arm64/j6lte_config.h`, which is
gitignored. The kernel will not build until real values are present. Review the
report against `docs/j6lte-hardware.md`.

## 3. Build the kernel

Fork this repository (public forks get free macOS minutes) and run the
build-only workflow. Pass the values from your preflight report; the defaults
are zero and are compile-only, never flashable:

```
gh workflow run xnu-j6lte.yml -R YOU/ios-j6lte \
  -f machine_config=J6LTE \
  -f dram_base=0x... -f dram_size=0x... \
  -f fb_base=0x... -f fb_width=720 -f fb_height=1480 \
  -f marker_pa=0x... -f initrd_base=0x... -f initrd_size=0x...
gh run download RUN_ID -R YOU/ios-j6lte -n xnu-j6lte-kernel -D xnu/out
```

The workflow injects those values into patch `0400` before applying the series,
then builds with `-mcpu=cortex-a53 -march=armv8-a+crypto`. Verify the output has
no LSE atomics. Record the run ID and SHA-256 in `J6LTE_PROGRESS.md`. For a
flashable kernel, rebuild locally with the real values: replace the
`/* J6LTE_CONFIG_DEFINES */` marker in `xnu/patches/0400-j6lte-board-target.patch`
with `#define` lines for `J6LTE_DRAM_BASE/SIZE`, `J6LTE_INITRD_BASE/SIZE`,
`J6LTE_FB_PA/WIDTH/HEIGHT/STRIDE/BLOCKS` and `J6LTE_MARKER_PA` (the CI workflow
shows the exact transformation). `tools/j6lte-preflight.py --emit-config` can
still record those values as a private header for reference:

```
python3 tools/j6lte-preflight.py backup/boot.img --emit-config \
  --dram-base 0x... --dram-size 0x... --marker-pa 0x... --fb-base 0x... \
  --initrd-base 0x... --initrd-size 0x... --force
```

## 4. Build the ADT and payload

```sh
python3 tools/mkadt_j6lte.py shim/out/j6lte.adt          # entry-only
python3 tools/mkpayload.py xnu/out/kernel.development.j6lte \
    shim/out/j6lte.adt shim/out/payload.bin \
    --cmdline 'debug=0xc serial=3 cpus=1 keepsyms=1 -enable_kprintf_spam -noprogress'
```

Add `rd=emmcroot0` only after the eMMC root is ready. Do not add Xiaomi/S7
boot arguments (`sweetfb_*`, `ufsroot0`, `cpus=6`).

## 5. Pack BOOT — host only

```sh
python3 tools/j6lte-pack-boot.py backup/boot.img \
    shim/j6lte/out/xnu-boot.img shim/out/boot-j6lte.img
```

The packer refuses to overwrite an existing output, checks the `ANDROID!`
header, DTBH and candidate size, and prints both SHA-256 hashes. It never opens
a block device.

## 6. Flash — only after approval

From TWRP, write the candidate to the BOOT partition identified in preflight,
read it back and compare hashes, then reboot. Nothing else is written. If the
phone does not come up, hold the recovery key combination. To restore, write the
hashed stock BOOT back.

## 7. Read the log

```sh
python3 tools/j6lte-log-pull.py /private/path/boot-log.txt \
    --partition /dev/block/mmcblk0pNN
```

Run from TWRP with adb root; the helper reads a bounded sector range from the
log partition chosen in preflight and checks that it lies inside a non-GPT,
non-EFS, non-RECOVERY range.

## 8. Build the iOS root (private)

From your IPSW's OS/SystemOS/AppOS images:

```sh
tools/mkiosroot.sh OS.dmg SystemOS.dmg AppOS.dmg ios16-root.img <SIZE_FROM_GPT>
sudo fsck.hfsplus -fy ios16-root.img
sudo mount -t hfsplus -o loop,force ios16-root.img /mnt/iosroot
sudo python3 tools/sweet-root-tweaks.py /mnt/iosroot
sudo umount /mnt/iosroot
img2simg ios16-root.img ios16-root.simg
```

`SIZE_FROM_GPT` must come from the J6's partition table. Keep the image out of
Git. Writing it to the phone requires explicit confirmation — it erases
Android's data on that partition.
