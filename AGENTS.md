# Working on the J6LTE port (Galaxy J6 SM-J600G/DS, Exynos 7870)

The target is the dual-SIM **SM-J600G/DS**; SM-J600FN is a single-SIM sibling on
the same `j6lte` board. Board-level code is shared, but RAM/eMMC size and GPT
layout must be read from the actual device — do not assume the sibling variant.

Read `J6LTE_PROGRESS.md` and `docs/j6lte-bringup.md` first. Record new device
evidence in `J6LTE_PROGRESS.md` and commit completed changes. Keep build
success, recovered markers, phone-screen reports and iOS runtime behaviour as
**separate claims** — never promote one into another.

## Device rules

- Only BOOT may be written during XNU trials. Keep the stock BOOT image and a
  TWRP backup of EFS (IMEI) off the phone and out of Git.
- Never write EFS, RECOVERY, modem, persist, bootloader or the GPT. Confirm any
  USERDATA or SYSTEM write with the user first; those erase Android data.
- Verify every candidate's size, header and readback hash before rebooting.
  Use a known-good recovery boot path (Power + Volume keys) to get back.
- Do not hard-code hardware addresses from another phone. Every J6 MMIO value
  must come from the J6's own BOOT DTB or downstream `exynos7870.dtsi`. The
  preflight tool is the source of truth; `j6lte_config.h` is private and
  gitignored.
- No Apple IPSW, firmware, device dump, IMEI, serial number or generated root
  image goes into Git.

## Donor files are history, not J6 evidence

`NOTES.md`, `A5XELTE_PROGRESS.md` and `HEROLTE_PROGRESS.md` describe the donor
phones. Do not edit them to imply J6 behaviour. New J6 observations go in
`J6LTE_PROGRESS.md`. The `donors/` directory next to this repository holds the
local clones used to produce this scaffold and is reference only.

## Original donor contributor instructions (reference)

- The donor projects update their active handoff in `NOTES.md` after each
  milestone with commits, CI run IDs and exact build/boot results. Distinguish
  observations from guesses. The same discipline applies here.
- Kernel builds use `gh` on a macOS runner; local single-file cross-compiles
  from a downloaded build tree are useful before spending a CI run.
- Restore the Android installation from the stock backups when done testing.
