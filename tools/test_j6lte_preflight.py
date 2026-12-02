#!/usr/bin/env python3
"""Offline regression test: synthetic Samsung BOOT/DTBH -> report + config.

No device required. Run: python3 tools/test_j6lte_preflight.py
"""
import argparse
import importlib.util
import struct
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    'j6lte_preflight', Path(__file__).with_name('j6lte-preflight.py'))
p = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p)


def synthetic_boot():
    fdt = p._build_test_fdt()
    dt = b'DTBH' + struct.pack('<2I', 2, 1)
    # chip=7870, platform, subtype, hw_rev, hw_rev_end, fdt_off, fdt_size, space
    dt += struct.pack('<8I', 7870, 0, 0, 1, 4, 0, len(fdt), 0) + fdt
    page = 2048
    ramdisk = b'RAMDISK' + bytes(1024)
    align = lambda n: (n + page - 1) // page * page
    header = bytearray(page)
    header[:8] = b'ANDROID!'
    struct.pack_into('<10I', header, 8, 0, 0x40205000, len(ramdisk), 0x42000000,
                     0, 0, 0x48000000, page, len(dt), 0)
    cmd = b'console=ttySAC0\0'
    header[64:64 + len(cmd)] = cmd
    assert len(header) == page
    return bytes(header) + ramdisk + bytes(align(len(ramdisk)) - len(ramdisk)) + \
        dt + b'SEANDROIDENFORCE'


def main():
    boot = synthetic_boot()
    text, parsed = p.report(boot, 7870)
    for expected in ('DTBH version=2 chip=7870', "model='SM-J600FN'",
                     '0x80000000..0xc0000000', 'clock-frequency=26000000',
                     'initrd-start=0x42000000',
                     'interrupt-controller@104e0000', 'simple-framebuffer@e0000000'):
        assert expected in text, (expected, text)
    args = argparse.Namespace(dram_base=0x80000000, dram_size=0x40000000,
                              marker_pa=0xBFFFF100, fb_base=None,
                              initrd_base=None, initrd_size=None,
                              fb_width=720, fb_height=1480)
    values = p.discovered(parsed[3], args)
    assert values['J6LTE_FB_PA'] == 0xE0000000, values
    assert values['J6LTE_FB_STRIDE'] == 2880, values
    assert values['J6LTE_FB_BLOCKS'] == 3, values  # 720*1480*4 = 4,262,400 B
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / 'j6lte_config.h'
        p.emit_config(values, target)
        body = target.read_text()
        assert '#define J6LTE_FB_PA 0xe0000000' in body, body
        try:
            p.emit_config(values, target)
        except SystemExit:
            pass
        else:
            raise AssertionError('emit_config overwrote without --force')
        p.emit_config(values, target, force=True)
    print('test OK: BOOT header, DTBH, FDT report and config emission')


if __name__ == '__main__':
    main()
