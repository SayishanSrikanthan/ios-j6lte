# J6LTE staged bring-up plan

The order is deliberate. Each stage must produce a *recorded* observation in
`J6LTE_PROGRESS.md` before the next one starts. Do not prepare or write the iOS
root until storage and memory are understood; do not enable GPU or Wi-Fi until
the console and root are stable.

## Stage 0 — host only

1. Back up EFS (IMEI), modem, persist, BOOT, RECOVERY and vbmeta from the J6.
   Store hashes in `J6LTE_PROGRESS.md`; keep the files outside Git and off the
   phone.
2. Extract the stock BOOT (2048-byte Android header + DTBH) and run:

   ```sh
   python3 tools/unpack_bootv2.py backup/boot.img dtb/boot_unpacked   # if v2 layout
   python3 tools/j6lte-preflight.py backup/boot.img --report docs/j6lte-hardware-report.txt
   python3 tools/j6lte-preflight.py backup/boot.img --emit-config
   ```

   The report must list memory ranges, initrd range, GIC registers, CPU MPIDRs
   and the timer frequency. If it does not, stop and fix the parser/input.
3. Confirm 4 KiB granules at EL1 (the a5xelte `tools/a5xelte-mmfr0/` module is
   the pattern). Linux's EL0 emulation masks `TGran16`; a userspace `mrs` is not
   sufficient.
4. Read GPT partition numbers/sizes and CRCs. Record the exact BOOT partition
   path used by TWRP for this phone.

**Gate:** no device writes yet.

## Stage 1 — 4 KiB MMU probe

Build the probe from `shim/j6lte/` (`build-probe4k.sh`, model). Pack it with
`tools/a5xelte-pack-probe.py` logic (J6 DTBH revision must be checked — the A5
packer accepts hardware revision 4 only; the J6 revision may differ). Verify
the candidate's `ANDROID!` header, size (< 32 MiB) and readback hash after
writing **only BOOT**. Reboot into recovery and read the ramoops/last_kmsg
result.

**Gate:** a live 4 KiB MMU result on this phone.

## Stage 2 — XNU entry and console

Build with `MACHINE_CONFIG=J6LTE` after `j6lte_config.h` exists. Pack the
`SWEETXNU` payload in the BOOT ramdisk and boot with a minimal command line:

```
debug=0xc serial=3 cpus=1 keepsyms=1 -enable_kprintf_spam -noprogress
```

Do **not** pass `rd=ufsroot0`, `sweetfb_*` or the S7 UFS arguments. Check for
the `J6XNU1` entry marker and early coloured rows on the DECON scanout. Then
confirm GICv2 and 26 MHz timer ticks without a panic.

**Gate:** dynamic C `kprintf` text visible, timer alive.

## Stage 3 — storage and root

1. `emmcprobe=1 rd=md0` → read GPT LBA1 from `0x13540000`. Confirm the paired
   32-bit FIFO reads.
2. HFS+ RAM-disk root → `hfs: mounted ...`.
3. Choose a persistent root partition **with user approval**. Size an HFSX
   image to the measured partition; the donor's 16 GiB command is not valid.
4. Only then enable eMMC writes and a persistent console log; target a verified
   GPT range and never the GPT itself.

**Gate:** root mounted by XNU, writable path demonstrated.

## Stage 4 — userland

Prepare the iOS root privately from *your* iPhone X 16.7.16 IPSW with
`tools/mkiosroot.sh` and `sweet-root-tweaks.py`; stage the first trial without
stock apps if the partition is tight. Boot with `rd=emmcroot0` and activate the
J6LTE AMFI/dyld guards. Confirm, in order: `/sbin/launchd` exec, dyld cache
registration on 4 KiB pages, `mount-phase-1`, daemons, `disp0` service, first
frame-present event, then touch/keys.

**Gate:** a photographed iOS home screen on the J6.

## Stage 5 — hardware enablement

Add one subsystem at a time, each with its own patch and evidence: touch
controller, battery/fuel gauge, physical buttons, display scaling, Mali-T830
(CPU rendering first), Wi-Fi, audio, camera. Keep the stock Android
installation recoverable between experiments.

## Reverting

Boot TWRP by keys, write back the hashed stock BOOT image, verify readback,
and reboot Android. USERDATA changes need a full restore from the pre-port
backup.
