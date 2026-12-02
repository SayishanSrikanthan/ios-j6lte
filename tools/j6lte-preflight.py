#!/usr/bin/env python3
"""Inspect a Samsung Galaxy J6 stock BOOT image without touching the phone.

Host-side only: never opens a block device, never flashes. It reads the Android
BOOT header, the DTBH table and the flattened device tree, then reports the
values the J6LTE port needs. With --emit-config it writes the private
pexpert/pexpert/arm64/j6lte_config.h (gitignored) that patch 0400 requires.

Usage:
  j6lte-preflight.py --self-test
  j6lte-preflight.py STOCK_BOOT --report REPORT [--chip 7870]
  j6lte-preflight.py STOCK_BOOT --emit-config --dram-base 0x... --dram-size 0x... \
      --marker-pa 0x... [--fb-base 0x...] [--initrd-base 0x... --initrd-size 0x...] \
      [--output dxb/xnu/pexpert/pexpert/arm64/j6lte_config.h] [--force]
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

FDT_MAGIC = 0xD00DFEED
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9


class Node:
    def __init__(self, name, parent=None):
        self.name = name
        self.base = name.split('@', 1)[0]
        self.parent = parent
        self.props = {}
        self.children = []

    def prop(self, key):
        return self.props.get(key)

    def u32(self, key, default=None):
        value = self.prop(key)
        if value is None or len(value) < 4:
            return default
        return struct.unpack_from('>I', value, 0)[0]

    def u64(self, key, default=None):
        value = self.prop(key)
        if value is None or len(value) < 8:
            return default
        return struct.unpack_from('>Q', value, 0)[0]

    def string(self, key, default=None):
        value = self.prop(key)
        if value is None:
            return default
        return value.split(b'\0', 1)[0].decode('utf-8', 'replace')

    def path(self):
        parts, node = [], self
        while node is not None and node.name:
            parts.append(node.name)
            node = node.parent
        return '/' + '/'.join(reversed(parts))

    def find(self, base):
        if self.base == base:
            return self
        for child in self.children:
            got = child.find(base)
            if got is not None:
                return got
        return None


def _be32(blob, pos):
    return struct.unpack_from('>I', blob, pos)[0]


def parse_fdt(blob):
    """Parse a flattened device tree into a Node tree plus reserved ranges."""
    if len(blob) < 40 or _be32(blob, 0) != FDT_MAGIC:
        raise ValueError('not a flattened device tree')
    (_, total, off_struct, off_strings, off_rsv, version, _, _,
     size_strings, _) = struct.unpack_from('>10I', blob, 0)
    if total > len(blob) or off_struct + size_strings > len(blob):
        raise ValueError('truncated device tree')
    if version < 16:
        raise ValueError(f'unsupported FDT version {version}')

    reserved = []
    pos = off_rsv
    while pos + 16 <= len(blob):
        addr, size = struct.unpack_from('>QQ', blob, pos)
        pos += 16
        if addr == 0 and size == 0:
            break
        reserved.append((addr, size))

    strings = blob[off_strings:off_strings + size_strings]
    stack, root, pos = [], None, off_struct
    while pos + 4 <= len(blob):
        token = _be32(blob, pos)
        pos += 4
        if token == BEGIN_NODE:
            end = blob.find(b'\0', pos)
            if end < 0:
                raise ValueError('unterminated node name')
            name = blob[pos:end].decode('utf-8', 'replace')
            pos = (end + 1 + 3) & ~3
            node = Node(name, stack[-1] if stack else None)
            if stack:
                stack[-1].children.append(node)
            elif root is None:
                root = node
            else:
                raise ValueError('multiple root nodes')
            stack.append(node)
        elif token == END_NODE:
            if not stack:
                raise ValueError('unbalanced END_NODE')
            stack.pop()
        elif token == PROP:
            length, nameoff = _be32(blob, pos), _be32(blob, pos + 4)
            pos += 8
            if nameoff >= len(strings):
                raise ValueError('property name offset out of range')
            nend = strings.find(b'\0', nameoff)
            name = strings[nameoff:nend if nend >= 0 else None].decode('utf-8', 'replace')
            if pos + length > len(blob):
                raise ValueError('truncated property')
            if not stack:
                raise ValueError('property outside node')
            stack[-1].props[name] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == NOP:
            continue
        elif token == END:
            break
        else:
            raise ValueError(f'unknown FDT token {token:#x}')
    if root is None:
        raise ValueError('no device tree root')
    return root, reserved


def parse_boot(boot):
    """Extract the DTBH table and the FDT blob from a Samsung BOOT image."""
    if boot[:8] != b'ANDROID!':
        raise ValueError('not an Android BOOT image')
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size,
     second_addr, tags_addr, page, dt_size, unused) = struct.unpack_from('<10I', boot, 8)
    if page not in (2048, 4096):
        raise ValueError(f'unexpected page size {page}')
    align = lambda n: (n + page - 1) // page * page
    dt_off = page + align(kernel_size) + align(ramdisk_size) + align(second_size)
    if dt_off + dt_size > len(boot):
        raise ValueError('BOOT image is truncated')
    return {
        'kernel_addr': kernel_addr, 'kernel_size': kernel_size,
        'ramdisk_addr': ramdisk_addr, 'ramdisk_size': ramdisk_size,
        'dt_size': dt_size,
        'tags_addr': tags_addr, 'page': page,
        'cmdline': boot[64:576].split(b'\0', 1)[0].decode('utf-8', 'replace'),
        'dt': boot[dt_off:dt_off + dt_size],
    }


def dtbh_entries(dt):
    if dt[:4] != b'DTBH':
        raise ValueError('BOOT DTB does not start with DTBH')
    version, count = struct.unpack_from('<2I', dt, 4)
    if not 1 <= count <= 64 or 12 + count * 32 > len(dt):
        raise ValueError('invalid DTBH table')
    # chip, platform, subtype, hw_rev, hw_rev_end, offset, size, space
    return version, [struct.unpack_from('<8I', dt, 12 + i * 32) for i in range(count)]


def fdt_from_boot(boot, chip):
    info = parse_boot(boot)
    version, entries = dtbh_entries(info['dt'])
    match = [e for e in entries if e[0] == chip]
    if not match:
        raise ValueError(f'DTBH has no entry for chip {chip}; '
                         'use --chip with the value printed by --report')
    entry = match[0]
    off, size = entry[5], entry[6]
    # Different Samsung DTBH producers express the offset from the DTBH start
    # or from just after the entry table. Accept both, but only if the FDT
    # magic actually matches.
    candidates = (off, off + 12 + len(entries) * 32)
    blob = None
    for candidate in candidates:
        if candidate + 4 <= len(info['dt']) and \
                struct.unpack_from('>I', info['dt'], candidate)[0] == FDT_MAGIC:
            blob = info['dt'][candidate:candidate + size]
            break
    if blob is None:
        raise ValueError('DTBH FDT offset does not point at a flattened device tree')
    root, reserved = parse_fdt(blob)
    return info, version, entry, root, reserved


def cell(node, key, index=0):
    value = node.prop(key)
    if value is None or len(value) < 4 * (index + 1):
        return None
    return _be32(value, index * 4)


def find_compatible(root, token):
    """First node whose compatible string contains token, searched depth-first."""
    found = []
    def walk(node):
        if token in (node.string('compatible') or ''):
            found.append(node)
        for kid in node.children:
            walk(kid)
    walk(root)
    return found[0] if found else None


def reg_ranges(node, address_cells, size_cells):
    """Decode a `reg` property with arbitrary address/size cell widths."""
    raw = node.prop('reg') or b''
    step = 4 * (address_cells + size_cells)
    ranges = []
    for offset in range(0, len(raw) - step + 1, step):
        values = [_be32(raw, offset + i * 4) for i in range(address_cells + size_cells)]
        base = 0
        for value in values[:address_cells]:
            base = (base << 32) | value
        size = 0
        for value in values[address_cells:]:
            size = (size << 32) | value
        ranges.append((base, size))
    return ranges


def report(boot, chip):
    info, version, entry, root, reserved = fdt_from_boot(boot, chip)
    out = []
    add = out.append
    add(f'sha256={hashlib.sha256(boot).hexdigest()}')
    add(f'boot_page={info["page"]} boot_cmdline={info["cmdline"]!r}')
    add(f'kernel_addr={info["kernel_addr"]:#x} kernel_size={info["kernel_size"]}')
    add(f'ramdisk_addr={info["ramdisk_addr"]:#x} ramdisk_size={info["ramdisk_size"]} '
        f'tags_addr={info["tags_addr"]:#x} dt_size={info["dt_size"]}')
    add(f'DTBH version={version} chip={entry[0]} platform={entry[1]:#x} '
        f'subtype={entry[2]:#x} hw_rev={entry[3]}..{entry[4]}')
    add(f'DTBH fdt_off={entry[5]:#x} fdt_size={entry[6]:#x}')
    add(f'model={root.string("model")!r} compatible={root.string("compatible")!r}')

    chosen = root.find('chosen')
    if chosen:
        for key in ('linux,initrd-start', 'linux,initrd-end', 'bootargs'):
            value = chosen.prop(key)
            if value is None:
                continue
            if key == 'bootargs':
                add(f'chosen:{key}={value.split(bytes([0]), 1)[0].decode("utf-8", "replace")!r}')
            elif len(value) >= 8:
                add(f'chosen:{key}={struct.unpack_from(">Q", value, 0)[0]:#x}')

    ac, sc = root.u32('#address-cells', 2), root.u32('#size-cells', 1)
    add('memory nodes:')
    for node in root.children:
        if node.base == 'memory':
            for base, size in reg_ranges(node, ac, sc):
                add(f'  {node.path()} {base:#x}..{base + size:#x} ({size:#x})')
    add(f'reserved entries={len(reserved)}')
    for addr, size in reserved[:16]:
        add(f'  reserve {addr:#x}..{addr + size:#x} ({size:#x})')

    gic = (find_compatible(root, 'gic-400') or find_compatible(root, 'cortex-a15-gic')
           or root.find('gic') or root.find('interrupt-controller'))
    if gic:
        reg = gic.prop('reg') or b''
        cells = [struct.unpack_from('>I', reg, i)[0] for i in range(0, len(reg) - 3, 4)]
        add(f'gic={gic.path()} compatible={gic.string("compatible")!r} reg={[hex(v) for v in cells]}')

    timer = root.find('timer')
    if timer:
        raw = timer.prop('interrupts') or b''
        ints = [struct.unpack_from('>I', raw, i)[0] for i in range(0, len(raw) - 3, 4)]
        add(f'timer clock-frequency={timer.u32("clock-frequency")} '
            f'interrupts={[hex(v) for v in ints]}')

    cpus = root.find('cpus')
    if cpus:
        regs = []
        for cpu in cpus.children:
            if cpu.base == 'cpu':
                regs.append(cell(cpu, 'reg', 1))
        add(f'cpus={len(regs)} MPIDR affinity1/0={regs}')

    for base in ('dwmmc0', 'dwmmc@13540000', 'mali', 'decon_fb', 'dsim',
                 'simple-framebuffer', 'i2c@13840000'):
        node = root.find(base)
        if node:
            add(f'{node.path()}: compatible={node.string("compatible")!r} '
                f'reg={node.prop("reg").hex() if node.prop("reg") else "-"}')

    return '\n'.join(out) + '\n', (info, version, entry, root, reserved)


def discovered(root, args):
    """Collect build-time values, refusing to guess anything unverifiable."""
    chosen = root.find('chosen')
    initrd_start = args.initrd_base
    initrd_size = args.initrd_size or 0
    if initrd_start is None and chosen:
        initrd_start = chosen.u64('linux,initrd-start')
        start, end = chosen.u64('linux,initrd-start'), chosen.u64('linux,initrd-end')
        if start is not None and end is not None and end > start:
            initrd_size = end - start

    fb = root.find('simple-framebuffer') or root.find('framebuffer')
    fb_base = args.fb_base
    fb_width = args.fb_width
    fb_height = args.fb_height
    if fb is not None and fb.prop('reg'):
        ranges = reg_ranges(fb, root.u32('#address-cells', 2), root.u32('#size-cells', 1))
        if ranges:
            fb_base = ranges[0][0]
        if fb.u32('width'):
            fb_width = fb.u32('width')
        if fb.u32('height'):
            fb_height = fb.u32('height')
    if fb_base is None:
        raise ValueError('no simple-framebuffer node: pass --fb-base from DECON/DTB evidence')
    stride = fb_width * 4
    blocks = (fb_width * fb_height * 4 + 0x1FFFFF) // 0x200000
    return {
        'J6LTE_INITRD_BASE': initrd_start,
        'J6LTE_INITRD_SIZE': initrd_size,
        'J6LTE_DRAM_BASE': args.dram_base,
        'J6LTE_DRAM_SIZE': args.dram_size,
        'J6LTE_FB_PA': fb_base,
        'J6LTE_FB_WIDTH': fb_width,
        'J6LTE_FB_HEIGHT': fb_height,
        'J6LTE_FB_STRIDE': stride,
        'J6LTE_FB_BLOCKS': blocks,
        'J6LTE_MARKER_PA': args.marker_pa,
    }


def emit_config(values, path, force=False):
    lines = [
        '/* Generated by tools/j6lte-preflight.py from your J6 stock BOOT DTB.',
        ' * Private, gitignored, and specific to that phone/firmware. */',
        '#ifndef _PEXPERT_ARM64_J6LTE_CONFIG_H',
        '#define _PEXPERT_ARM64_J6LTE_CONFIG_H',
        '',
    ]
    for key, value in values.items():
        if value is None:
            raise ValueError(f'missing value for {key}')
        lines.append(f'#define {key} {value:#x}' if isinstance(value, int) and key != 'J6LTE_FB_BLOCKS'
                     else f'#define {key} {value}')
    lines += ['', '#endif /* _PEXPERT_ARM64_J6LTE_CONFIG_H */', '']
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        raise SystemExit(f'{path} exists; use --force to regenerate')
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path


def _build_test_fdt():
    """Build a minimal FDT in memory to exercise the parser offline."""
    strings, props, children = bytearray(), {}, []
    def nameoff(name):
        off = len(strings)
        strings.extend(name.encode() + b'\0')
        return off
    def prop(name, data):
        return name, data
    root_props = [prop('compatible', b'samsung,exynos7870\0samsung,armv8\0'),
                  prop('model', b'SM-J600FN\0')]
    chosen = Node('chosen')
    chosen.props['linux,initrd-start'] = struct.pack('>Q', 0x42000000)
    chosen.props['linux,initrd-end'] = struct.pack('>Q', 0x42800000)
    gic = Node('interrupt-controller@104e0000')
    gic.props['compatible'] = b'arm,cortex-a15-gic\0'
    gic.props['reg'] = struct.pack('>4I', 0x104E1000, 0x1000, 0x104E2000, 0x1000)
    timer = Node('timer')
    timer.props['clock-frequency'] = struct.pack('>I', 26000000)
    timer.props['interrupts'] = struct.pack('>4I', 1, 13, 0xff01, 1)
    mem = Node('memory@80000000')
    # Root defaults to #address-cells=2, #size-cells=1, as on Exynos:
    #   reg = <0 0x80000000 0x40000000>  (2 address cells + 1 size cell)
    mem.props['reg'] = struct.pack('>3I', 0, 0x80000000, 0x40000000)
    fb = Node('simple-framebuffer@e0000000')
    fb.props['reg'] = struct.pack('>3I', 0, 0xE0000000, 0x400000)
    fb.props['width'] = struct.pack('>I', 720)
    fb.props['height'] = struct.pack('>I', 1480)
    children = [chosen, gic, timer, mem, fb]

    struct_block = bytearray()
    def add_prop(name, data):
        no = nameoff(name)
        struct_block.extend(struct.pack('>III', PROP, len(data), no))
        struct_block.extend(data)
        struct_block.extend(b'\0' * (-len(data) % 4))
    struct_block.extend(struct.pack('>I', BEGIN_NODE) + b'\0\0\0\0')
    for name, data in root_props:
        add_prop(name, data)
    for child in children:
        struct_block.extend(struct.pack('>I', BEGIN_NODE) + child.name.encode() + b'\0')
        struct_block.extend(b'\0' * (-(len(child.name) + 1) % 4))
        for key, data in child.props.items():
            add_prop(key, data)
        struct_block.extend(struct.pack('>I', END_NODE))
    struct_block.extend(struct.pack('>I', END_NODE))
    struct_block.extend(struct.pack('>I', END))

    off_rsv = 40
    rsv = struct.pack('>QQQQ', 0x40000000, 0x1000, 0, 0)
    off_struct = off_rsv + len(rsv)
    off_strings = off_struct + len(struct_block)
    total = off_strings + len(strings)
    header = struct.pack('>10I', FDT_MAGIC, total, off_struct, off_strings, off_rsv,
                         17, 0, 0, len(strings), len(struct_block))
    return header + rsv + bytes(struct_block) + bytes(strings)


def self_test():
    root, reserved = parse_fdt(_build_test_fdt())
    assert root.string('model') == 'SM-J600FN', root.string('model')
    assert root.string('compatible').startswith('samsung,exynos7870')
    assert root.find('chosen').u64('linux,initrd-start') == 0x42000000
    assert root.find('interrupt-controller').u32('reg') == 0x104E1000
    assert root.find('timer').u32('clock-frequency') == 26000000
    assert root.find('simple-framebuffer').u32('width') == 720
    assert reserved == [(0x40000000, 0x1000)], reserved
    print('self-test OK: FDT header, nodes, properties and reserved ranges')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('boot', nargs='?', type=Path, help='stock Samsung BOOT image')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--report', type=Path, help='write a text report here')
    parser.add_argument('--emit-config', action='store_true',
                        help='write the private j6lte_config.h')
    parser.add_argument('--chip', type=int, default=7870, help='DTBH chip id (default 7870)')
    parser.add_argument('--dram-base', type=lambda v: int(v, 0))
    parser.add_argument('--dram-size', type=lambda v: int(v, 0))
    parser.add_argument('--marker-pa', type=lambda v: int(v, 0))
    parser.add_argument('--initrd-base', type=lambda v: int(v, 0),
                        help='live chosen:linux,initrd-start (bootloader patches the DTB)')
    parser.add_argument('--initrd-size', type=lambda v: int(v, 0))
    parser.add_argument('--fb-base', type=lambda v: int(v, 0))
    parser.add_argument('--fb-width', type=int, default=720)
    parser.add_argument('--fb-height', type=int, default=1480)
    parser.add_argument('--output', type=Path,
                        help='header destination (default: repository pexpert path)')
    parser.add_argument('--force', action='store_true',
                        help='overwrite an existing generated header')
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.boot is None:
        parser.error('BOOT image required unless --self-test')
    boot = args.boot.read_bytes()
    text, parsed = report(boot, args.chip)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding='utf-8')
        print(f'{args.report}: report written')
    else:
        sys.stdout.write(text)
    if args.emit_config:
        if args.dram_base is None or args.dram_size is None or args.marker_pa is None:
            raise SystemExit('--emit-config needs --dram-base, --dram-size and --marker-pa '
                             'from your own DTB/reserved RAM; no defaults are guessed')
        values = discovered(parsed[3], args)
        target = args.output or (Path(__file__).resolve().parent.parent /
                                 'pexpert/pexpert/arm64/j6lte_config.h')
        path = emit_config(values, target, force=args.force)
        print(f'{path}: generated (private, gitignored)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
