#!/usr/bin/env python3
"""Read selected properties from the J6's LIVE /proc/device-tree via root ADB.

The boot.img DTB is stale: Samsung's bootloader patches memory nodes before
handoff. This tool reports what the running kernel actually sees. Read-only.
"""
import struct
import subprocess
import sys

PATHS = [
    '/proc/device-tree/model',
    '/proc/device-tree/compatible',
    '/proc/device-tree/chosen/linux,initrd-start',
    '/proc/device-tree/chosen/linux,initrd-end',
    '/proc/device-tree/chosen/bootargs',
]
MEMORY = ['100000000', '40000000', '80000000']


def read(path):
    result = subprocess.run(['adb', 'exec-out', f'cat {path}'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0 or not result.stdout:
        return None
    return result.stdout


def show(path):
    data = read(path)
    if data is None:
        return
    if len(data) >= 4 and len(data) % 4 == 0 and path.endswith(('reg', 'start', 'end')):
        values = struct.unpack('>' + 'I' * (len(data) // 4), data)
        print(f'{path} = {[hex(v) for v in values]}')
    else:
        print(f'{path} = {data.split(bytes([0]), 1)[0].decode("utf-8", "replace")!r}')


def main():
    who = subprocess.run(['adb', 'shell', 'id'], stdout=subprocess.PIPE,
                         text=True).stdout
    if 'uid=0(root)' not in who:
        raise SystemExit('root ADB required (boot TWRP first)')
    for path in PATHS:
        show(path)
    for unit in MEMORY:
        show(f'/proc/device-tree/memory@{unit}/reg')
    print('framebuffer: see kernel cmdline s3cfb.bootloaderfb (not a DT property)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
