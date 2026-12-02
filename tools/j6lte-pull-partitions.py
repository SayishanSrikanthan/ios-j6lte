#!/usr/bin/env python3
"""Pull critical J6 partitions from rooted recovery. READ ONLY on the device.

Usage (phone in TWRP with root ADB):
  python3 tools/j6lte-pull-partitions.py

Writes raw images to gitignored backup/ and prints SHA-256 hashes. Refuses to
include USERDATA, SYSTEM, CACHE, modem/radio-adjacent partitions unless an
explicit allow-list flag is given. No writes are sent to the phone.
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
BACKUP = ROOT / 'backup'
SAFE = {
    'BOOT', 'RECOVERY', 'EFS', 'CPEFS', 'PARAM', 'DTBO', 'PERSISTENT',
    'MISC', 'OMR', 'NAD_FW', 'NAD_REFER', 'CP_DEBUG',
    'm9kefs1', 'm9kefs2', 'm9kefs3',
}
REFUSE = {'USERDATA', 'SYSTEM', 'CACHE', 'RADIO', 'HIDDEN', 'VENDOR', 'ODM'}


def adb(args, binary=False):
    result = subprocess.run(['adb'] + args, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True)
    return result.stdout if binary else result.stdout.decode('utf-8', 'replace')


def partition_sizes():
    text = adb(['shell', 'cat /proc/partitions'])
    sizes = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[3].startswith('mmcblk0p'):
            sizes[parts[3]] = int(parts[2]) * 1024  # #blocks are 1 KiB units
    return sizes


def by_name():
    # Stock Android exposes /dev/block/by-name; TWRP usually only exposes it
    # under /dev/block/platform/<controller>/by-name.
    for path in ('/dev/block/by-name',
                 '/dev/block/platform/13540000.dwmmc0/by-name'):
        result = subprocess.run(['adb', 'shell', f'ls -l {path}'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode == 0 and result.stdout:
            lines = result.stdout.decode('utf-8', 'replace').splitlines()
            break
    else:
        raise SystemExit('no by-name directory found on device')
    mapping = {}
    for line in lines:
        m = re.search(r'(\S+)\s+->\s+(/dev/block/\S+)', line)
        if m:
            mapping[m.group(1)] = m.group(2)
    return mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include', nargs='*', default=[],
                        help='extra partition names to include (explicit only)')
    parser.add_argument('--list-only', action='store_true')
    args = parser.parse_args()
    ident = adb(['shell', 'getprop ro.product.model']).strip()
    if ident != 'SM-J600G':
        raise SystemExit(f'unexpected model {ident!r}; refusing')
    who = adb(['shell', 'id'])
    if 'uid=0(root)' not in who:
        raise SystemExit('root ADB required; boot TWRP first')
    names, sizes = by_name(), partition_sizes()
    targets = SAFE | set(args.include)
    forbidden = targets & REFUSE
    if forbidden:
        raise SystemExit(f'refusing destructive/large partitions: {sorted(forbidden)}')
    if args.list_only:
        for name in sorted(targets):
            if name in names:
                print(f'{name:12s} {names[name]:24s} {sizes.get(names[name].split("/")[-1], 0):>10d} bytes')
        return 0
    BACKUP.mkdir(exist_ok=True)
    for name in sorted(targets):
        if name not in names:
            print(f'warning: no partition named {name}', file=sys.stderr)
            continue
        dev = names[name]
        expected = sizes.get(dev.split('/')[-1])
        out = BACKUP / f'{name}.img'
        if out.exists():
            print(f'skip {name}: {out} exists')
            continue
        data = adb(['exec-out', f'dd if={dev} bs=1048576 2>/dev/null'], binary=True)
        if expected and len(data) != expected:
            raise SystemExit(f'{name}: read {len(data)} bytes, expected {expected}')
        out.write_bytes(data)
        print(f'{name:12s} {len(data):>10d} bytes  sha256={hashlib.sha256(data).hexdigest()}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
