#!/usr/bin/env python3
"""Build a J6LTE (SM-J600FN, Exynos 7870) Apple Device Tree.

Derived from mkadt_a5xelte.py / mkadt_herolte.py. Addresses come from Samsung's
downstream exynos7870.dtsi and must be cross-checked against the phone's own
BOOT DTB with tools/j6lte-preflight.py. Nothing here is device-verified.

The default build is an entry-only ADT: no iOS identity, no storage node and no
framebuffer service. --userland adds the iPhone X identity and the minimum
MobileGestalt/userland nodes, and requires an explicit framebuffer base.
"""
import argparse
import os
from pathlib import Path

import adt
import mkadt

SOC_BASE = 0x10000000        # arm-io ranges base; child regs are relative to it
GICD_PA, GICC_PA = 0x104E1000, 0x104E2000
VTIMER_INTID = 27            # PPI 11 on the architected timer
EMMC_PA = 0x13540000
MALI_REL = 0x01400000        # 0x11400000 absolute
TIMEBASE = 26000000
CPU_CLOCK = 1600000000
MEM_CLOCK = 933000000        # LPDDR3-933
CANVAS = (720, 1480)


def set_prop(node, name, value):
    for i, (key, _flags, _value) in enumerate(node.props):
        if key == name:
            node.props[i] = (key, 0, value)
            return
    node.props.append((name, 0, value))


def child(node, name):
    for candidate in node.children:
        if candidate.prop('name') == mkadt.cstr(name):
            return candidate
    raise ValueError(f'missing donor ADT node {name}')


def _next_phandle(root):
    import struct
    seen = []
    def walk(node):
        raw = node.prop('AAPL,phandle')
        if raw and len(raw) >= 4:
            seen.append(struct.unpack('<I', raw)[0])
        for kid in node.children:
            walk(kid)
    walk(root)
    return max(seen, default=0) + 1


def add_product_bits(root, canvas):
    """Nodes the iOS 16 userland expects (from the herolte builder)."""
    try:
        product = child(root, 'product')
    except ValueError:
        # No real D22AP device tree was supplied. A synthetic /product is not
        # enough for MobileGestalt; --donor is required for a real userland.
        product = mkadt.node('product', [('AAPL,phandle', mkadt.u32(_next_phandle(root)))])
        root.children.append(product)
    set_prop(product, 'artwork-display-gamut', mkadt.cstr('sRGB'))
    # The panel is 720x1480; present it at @2x so UIKit sees a 360x740 class
    # instead of the donor's 1125x2436 @3x (which would scale badly).
    set_prop(product, 'artwork-device-subtype', mkadt.u32(canvas[1]))
    set_prop(product, 'artwork-scale-factor', mkadt.u32(2))
    handle = _next_phandle(root)
    if not any(c.prop('name') == mkadt.cstr('haptics') for c in product.children):
        product.children.append(mkadt.node('haptics', [
            ('AAPL,phandle', mkadt.u32(handle)),
            ('closed-loop', mkadt.u32(1)),
            ('supports-3rd-party-haptics', mkadt.u32(1)),
        ]))
        handle += 1
    arm_io = child(root, 'arm-io')
    names = {c.prop('name') for c in arm_io.children}
    if mkadt.cstr('bluetooth') not in names:
        arm_io.children.append(mkadt.node('bluetooth', [
            ('device_type', mkadt.cstr('bluetooth')),
            ('compatible', mkadt.cstr('bluetooth,n88')),
            ('transport-speed', mkadt.u32(3000000)),
            ('transport-encoding', mkadt.u32(3)),
            ('vendor-id', mkadt.u32(0x05AC)),
            ('product-id', mkadt.u32(0x12A0)),
            ('coex', mkadt.u32(2)),
            ('local-mac-address', bytes((0x02, 0x48, 0x45, 0x52, 0x4F, 0x02))),
        ]))
    if mkadt.cstr('isp') not in names:
        arm_io.children.append(mkadt.node('isp', [
            ('camera-rear', mkadt.u32(1)),
            ('camera-front', mkadt.u32(1)),
        ]))


def build(dram, canvas=CANVAS, boot_mpidr=0, userland=False, framebuffer=None,
          donor=None):
    root = mkadt.build(seed=os.urandom(64), qemu=True, donor=donor)
    identity = b''
    if userland:
        identity = mkadt.cstr('D22AP') + mkadt.cstr('iPhone10,3')
    set_prop(root, 'compatible', identity + mkadt.cstr('samsung,j6lte') +
             mkadt.cstr('samsung,exynos7870') + mkadt.cstr('AppleARM'))
    if userland:
        set_prop(root, 'model', mkadt.cstr('iPhone10,3'))
        set_prop(root, 'target-type', mkadt.cstr('D22'))
        set_prop(root, 'target-sub-type', mkadt.cstr('D22AP'))
    chosen = child(root, 'chosen')
    set_prop(chosen, 'dram-base', mkadt.u64(dram[0]))
    set_prop(chosen, 'dram-size', mkadt.u64(dram[1]))
    set_prop(chosen, 'firmware-version', mkadt.cstr('j6lte-entry'))
    set_prop(chosen, 'system-firmware-version', mkadt.cstr('j6lte-entry'))
    if userland:
        set_prop(chosen, 'display-scale', mkadt.u32(2))
        # Synthetic locally administered addresses; never the phone's real ones.
        for name, last in (('wifi0', 1), ('bluetooth0', 2), ('ethernet0', 3)):
            set_prop(chosen, f'mac-address-{name}', bytes((0x02, 0x48, 0x45, 0x52, 0x4F, last)))

    buttons = child(root, 'buttons')
    # The J6 has no physical Home button; the donor's gesture type is 2.
    set_prop(buttons, 'home-button-type', mkadt.u32(2 if userland else 0))

    cpus = child(root, 'cpus')
    cpu0 = child(cpus, 'cpu0')
    set_prop(cpu0, 'compatible', mkadt.cstr('arm,cortex-a53') + mkadt.cstr('ARM,v8'))
    set_prop(cpu0, 'reg', mkadt.u32(boot_mpidr))
    set_prop(cpu0, 'timebase-frequency', mkadt.u32(TIMEBASE))
    set_prop(cpu0, 'clock-frequency', mkadt.u32(CPU_CLOCK))
    set_prop(cpu0, 'memory-frequency', mkadt.u32(MEM_CLOCK))
    for logical in range(1, 8):
        cluster, core = divmod(logical, 4)
        mpidr = (cluster << 8) | core
        cpus.children.append(mkadt.node(f'cpu{logical}', [
            ('device_type', mkadt.cstr('cpu')),
            ('compatible', mkadt.cstr('arm,cortex-a53') + mkadt.cstr('ARM,v8')),
            ('reg', mkadt.u32(mpidr)),
            ('cpu-id', mkadt.u32(logical)),
            ('cluster-id', mkadt.u32(cluster)),
            ('cluster-type', mkadt.u32(0)),
            ('die-cluster-id', mkadt.u32(cluster)),
            ('cluster-core-id', mkadt.u32(core)),
            ('l2-cache-id', mkadt.u32(cluster)),
            ('l3-cache-id', mkadt.u32(0)),
            ('state', mkadt.cstr('stopped')),
            ('timebase-frequency', mkadt.u32(TIMEBASE)),
            ('clock-frequency', mkadt.u32(CPU_CLOCK)),
            ('bus-frequency', mkadt.u32(100000000)),
            ('memory-frequency', mkadt.u32(MEM_CLOCK)),
            ('peripheral-frequency', mkadt.u32(TIMEBASE)),
            ('fixed-frequency', mkadt.u32(TIMEBASE)),
        ]))

    arm_io = child(root, 'arm-io')
    set_prop(arm_io, 'device_type', mkadt.cstr('j6lte-io'))
    set_prop(arm_io, 'compatible', mkadt.cstr('samsung,exynos7870-io') +
             mkadt.cstr('arm-io'))
    set_prop(arm_io, 'ranges', mkadt.u64(0, SOC_BASE, 0xF0000000))
    arm_io.children = [n for n in arm_io.children if n.prop('name') == mkadt.cstr('wdt')]
    arm_io.children.append(mkadt.node('gic', [
        ('compatible', mkadt.cstr('arm,cortex-a15-gic')),
        ('interrupt-controller', mkadt.cstr('master')),
        ('virtual-timer-intid', mkadt.u32(VTIMER_INTID)),
        ('reg', mkadt.u64(GICD_PA - SOC_BASE, 0x1000,
                          GICC_PA - SOC_BASE, 0x1000)),
    ]))
    arm_io.children.append(mkadt.node('disp0', [
        ('device_type', mkadt.cstr('display-subsystem')),
        # SweetFramebuffer.cpp matches 'samsung,a5xelte-display'; keep it.
        ('compatible', mkadt.cstr('samsung,a5xelte-display') +
         mkadt.cstr('samsung,j6lte-display')),
        ('canvas-width', mkadt.u32(canvas[0])),
        ('canvas-height', mkadt.u32(canvas[1])),
    ]))
    arm_io.children.append(mkadt.node('gpu', [
        ('device_type', mkadt.cstr('gpu')),
        ('compatible', mkadt.cstr('samsung,exynos7870-mali')),
        ('reg', mkadt.u64(MALI_REL, 0x5000)),
        ('cmu-reg', mkadt.u64(0x01460000, 0x1000)),
        ('pmu-reg', mkadt.u64(0x00460000, 0x5000)),
    ]))

    root.children = [n for n in root.children if n.prop('name') not in
                     (mkadt.cstr('sweet-fbcon'), mkadt.cstr('sweet-ufs'))]
    if framebuffer is not None:
        base, width, height = framebuffer
        # Keep the donor's node name: pe_serial.c looks up 'a5xelte-fbcon'
        # by name. It is an interface name, not a hardware claim.
        root.children.append(mkadt.node('a5xelte-fbcon', [
            ('reg', mkadt.u64(base, width * height * 4)),
            ('width', mkadt.u32(width)),
            ('height', mkadt.u32(height)),
            ('stride', mkadt.u32(width * 4)),
        ]))
    # bsd/dev/a5xelte_emmc.c looks up '/a5xelte-emmc' and checks reg == 0x13540000.
    root.children.append(mkadt.node('a5xelte-emmc', [
        ('reg', mkadt.u64(EMMC_PA, 0x2000)),
    ]))
    if userland:
        add_product_bits(root, canvas)
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('output', type=Path)
    parser.add_argument('--dram-base', type=lambda v: int(v, 0), required=True,
                        help='isolated XNU DRAM base from the J6 DTB')
    parser.add_argument('--dram-size', type=lambda v: int(v, 0), required=True,
                        help='size of that DRAM window')
    parser.add_argument('--canvas', default='720x1480',
                        help='presented iOS canvas WxH (default 720x1480)')
    parser.add_argument('--boot-mpidr', type=lambda v: int(v, 0), default=0,
                        help='MPIDR affinity value of cpu0 (default 0; verify in DTB)')
    parser.add_argument('--fb-base', type=lambda v: int(v, 0),
                        help='DECON scanout PA from j6lte_config.h (userland only)')
    parser.add_argument('--fb-width', type=int, default=720)
    parser.add_argument('--fb-height', type=int, default=1480)
    parser.add_argument('--userland', action='store_true',
                        help='add iPhone X identity and userland nodes')
    parser.add_argument('--donor', type=Path,
                        help='real DeviceTree.d22ap payload for /product')
    args = parser.parse_args()
    canvas = tuple(int(v) for v in args.canvas.lower().split('x'))
    if len(canvas) != 2:
        raise SystemExit('--canvas must be WxH')
    framebuffer = None
    if args.userland:
        if args.fb_base is None:
            raise SystemExit('--userland needs --fb-base from j6lte_config.h')
        framebuffer = (args.fb_base, args.fb_width, args.fb_height)
    root = build((args.dram_base, args.dram_size), canvas, args.boot_mpidr,
                 args.userland, framebuffer,
                 str(args.donor) if args.donor else None)
    blob = adt.serialize(root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(blob)
    print(f'{args.output}: {len(blob)} bytes '
          f'(canvas={canvas[0]}x{canvas[1]}, userland={args.userland})')


if __name__ == '__main__':
    main()
