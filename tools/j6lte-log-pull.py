#!/usr/bin/env python3
"""Pull the J6LTE persistent console log from TWRP (host-side, read only).

Usage (from the host, with the phone in TWRP and adb root):

  python3 tools/j6lte-log-pull.py /private/path/boot-log.txt \
      --partition /dev/block/mmcblk0pNN [--count 8193]

The partition must be chosen from the J6's own GPT report (see
tools/j6lte-preflight.py). This tool refuses obvious critical partitions, never
writes to the phone, and keeps the raw dump beside the decoded text. Both files
may contain device identifiers: keep them outside Git.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

FORBIDDEN = re.compile(r'(?i)(efs|modem|persist|bootloader|recovery|vbmeta|gpt|'
                       r'frp|omr|metadata|param|preload|factory|p[123]$)')


def printable(data):
    """Extract printable runs so an unknown log header still yields readable text."""
    runs, current = [], bytearray()
    for byte in data:
        if 32 <= byte < 127 or byte in (9, 10, 13):
            current.append(byte)
        else:
            if len(current) >= 4:
                runs.append(bytes(current))
            current = bytearray()
    if len(current) >= 4:
        runs.append(bytes(current))
    return b'\n'.join(runs).decode('ascii', 'replace')


def adb(args, capture=False):
    command = ['adb'] + args
    if capture:
        return subprocess.run(command, check=True, capture_output=True).stdout
    subprocess.run(command, check=True)
    return b''


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('output', type=Path, help='absolute private output path')
    parser.add_argument('--partition', required=True,
                        help='block device from the J6 GPT, e.g. /dev/block/mmcblk0p20')
    parser.add_argument('--count', type=int, default=8193,
                        help='512-byte sectors to read (default 8193 = ~4 MiB)')
    parser.add_argument('--skip', type=int, default=0, help='starting sector')
    args = parser.parse_args()
    if not args.output.is_absolute():
        raise SystemExit('output path must be absolute and private')
    if args.count <= 0 or args.count > 65536 or args.skip < 0:
        raise SystemExit('invalid sector range')
    if FORBIDDEN.search(args.partition):
        raise SystemExit(f'refusing critical partition {args.partition!r}')
    if not args.partition.startswith('/dev/block/'):
        raise SystemExit('partition must be an absolute /dev/block/ path')

    resolved = adb(['shell', f'readlink -f {args.partition}'], capture=True)
    resolved = resolved.decode(errors='replace').strip().splitlines()
    if not resolved or resolved[0] != args.partition:
        raise SystemExit(f'partition unavailable: {resolved!r}')

    raw_path = args.output.with_suffix(args.output.suffix + '.bin')
    with raw_path.open('wb') as handle:
        command = ['exec-out', f'dd if={args.partition} bs=512 '
                               f'skip={args.skip} count={args.count} 2>/dev/null']
        subprocess.run(['adb'] + command, check=True, stdout=handle)
    data = raw_path.read_bytes()
    if not data:
        raise SystemExit(f'empty readback from {args.partition}')
    text = printable(data)
    args.output.write_text(text, encoding='utf-8')
    print(f'{raw_path}: {len(data)} raw bytes')
    print(f'{args.output}: decoded from {args.partition}')
    if b'J6XLOG1' in data or b'A5XLOG1' in data:
        print('log header found')
    else:
        print('warning: no known log header; text is a printable-run fallback', file=sys.stderr)


if __name__ == '__main__':
    main()
