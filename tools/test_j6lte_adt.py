#!/usr/bin/env python3
"""Offline checks for the J6LTE ADT builder (driver lookup names, GIC, canvas)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import adt
import mkadt
import mkadt_j6lte as builder


def names(node):
    result = []
    def walk(n):
        raw = n.prop('name')
        if raw:
            result.append(raw.split(b'\0', 1)[0].decode())
        for kid in n.children:
            walk(kid)
    walk(node)
    return result


def main():
    dram = (0x80000000, 0x20000000)
    entry = builder.build(dram)
    blob = adt.serialize(entry)
    root, _ = adt.parse(blob)
    ns = names(root)
    assert 'a5xelte-emmc' in ns, ns
    assert 'j6lte-emmc' not in ns
    assert 'a5xelte-fbcon' not in ns  # entry-only has no framebuffer service
    assert 'sweet-ufs' not in ns and 'sweet-fbcon' not in ns
    arm_io = next(n for n in root.children if n.prop('name') == mkadt.cstr('arm-io'))
    gic_node = next(n for n in arm_io.children if n.prop('name') == mkadt.cstr('gic'))
    reg = gic_node.prop('reg')
    assert int.from_bytes(reg[:8], 'little') == 0x004E1000, reg.hex()
    assert int.from_bytes(reg[16:24], 'little') == 0x004E2000, reg.hex()
    chosen = next(n for n in root.children if n.prop('name') == mkadt.cstr('chosen'))
    assert int.from_bytes(chosen.prop('dram-base'), 'little') == dram[0]
    assert int.from_bytes(chosen.prop('dram-size'), 'little') == dram[1]

    user = builder.build(dram, userland=True, framebuffer=(0xE0000000, 720, 1480))
    un = names(adt.parse(adt.serialize(user))[0])
    assert 'a5xelte-fbcon' in un, un
    assert 'j6lte-fbcon' not in un
    assert 'D22AP' in user.prop('compatible').decode('utf-8', 'replace')
    ur, _ = adt.parse(adt.serialize(user))
    uchosen = next(n for n in ur.children if n.prop('name') == mkadt.cstr('chosen'))
    assert int.from_bytes(uchosen.prop('display-scale'), 'little') == 2
    print('test OK: ADT driver names, GICv2 registers, DRAM and @2x canvas')


if __name__ == '__main__':
    main()
