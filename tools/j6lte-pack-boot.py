#!/usr/bin/env python3
"""Inspect or repack a Galaxy J6 (SM-J600FN) Samsung BOOT image.

Host-side only: never opens a block device and never flashes. Stock BOOT and
every output may contain private data; keep them outside Git.

  info STOCK                         print header, Image header and DTBH
  pack STOCK IMAGE OUT [--append P] [--ramdisk R] [--partition-size N]
                                      replace the kernel with IMAGE (probe or
                                      XNU loader), keep the stock DTBH, append
                                      a SWEETXNU payload after the image, or
                                      replace the ramdisk.

The packer refuses an existing output, checks the DTBH chip id and prints both
SHA-256 hashes so the written candidate can be compared by readback.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

ARM64_MAGIC = b'ARMd'
MAX_BOOT = 32 * 1024 * 1024


def parse(boot):
    if boot[:8] != b'ANDROID!':
        raise SystemExit('not an Android BOOT image')
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size,
     second_addr, tags_addr, page, dt_size, unused) = struct.unpack_from('<10I', boot, 8)
    if page not in (2048, 4096):
        raise SystemExit(f'unexpected page size {page}')
    align = lambda n: (n + page - 1) // page * page
    kernel_off = page
    ramdisk_off = kernel_off + align(kernel_size)
    second_off = ramdisk_off + align(ramdisk_size)
    dt_off = second_off + align(second_size)
    if dt_off + dt_size > len(boot):
        raise SystemExit('BOOT image is truncated')
    return {
        'kernel_addr': kernel_addr, 'ramdisk_addr': ramdisk_addr,
        'second_addr': second_addr, 'tags_addr': tags_addr, 'page': page,
        'align': align, 'unused': unused,
        'name': boot[48:64].split(b'\0')[0].decode(errors='replace'),
        'cmdline': boot[64:576].split(b'\0')[0].decode(errors='replace'),
        'kernel': boot[kernel_off:kernel_off + kernel_size],
        'ramdisk': boot[ramdisk_off:ramdisk_off + ramdisk_size],
        'second': boot[second_off:second_off + second_size],
        'dt': boot[dt_off:dt_off + dt_size],
    }


def image_header(kernel):
    if len(kernel) < 64 or kernel[56:60] != ARM64_MAGIC:
        return None
    return struct.unpack_from('<3Q', kernel, 8)  # text_offset, image_size, flags


def dtbh_entries(dt):
    if dt[:4] != b'DTBH':
        raise SystemExit('BOOT DTB does not start with DTBH')
    version, count = struct.unpack_from('<2I', dt, 4)
    if not 1 <= count <= 64 or 12 + count * 32 > len(dt):
        raise SystemExit('invalid DTBH table')
    # chip, platform, subtype, hw_rev, hw_rev_end, offset, size, space
    return version, [struct.unpack_from('<8I', dt, 12 + i * 32) for i in range(count)]


def cmd_info(args):
    boot = args.stock.read_bytes()
    b = parse(boot)
    print(f'bytes={len(boot)} sha256={hashlib.sha256(boot).hexdigest()}')
    print(f'page={b["page"]} name={b["name"]!r}')
    print(f'kernel={len(b["kernel"])} at {b["kernel_addr"]:#x}')
    print(f'ramdisk={len(b["ramdisk"])} at {b["ramdisk_addr"]:#x}')
    print(f'second={len(b["second"])} at {b["second_addr"]:#x} tags={b["tags_addr"]:#x}')
    print(f'dt={len(b["dt"])} unused={b["unused"]:#x}')
    print(f'cmdline={b["cmdline"]!r}')
    hdr = image_header(b['kernel'])
    if hdr:
        print('arm64 Image: text_offset={:#x} image_size={:#x} flags={:#x}'.format(*hdr))
    else:
        print(f'kernel is not a raw arm64 Image (starts {b["kernel"][:4].hex()})')
    version, entries = dtbh_entries(b['dt'])
    print(f'DTBH version={version} entries={len(entries)}')
    for e in entries:
        print('  chip={} platform={:#x} subtype={:#x} hw_rev={}..{} '
              'fdt_off={:#x} fdt_size={:#x}'.format(*e[:7]))


def cmd_pack(args):
    if args.output.exists():
        raise SystemExit('output exists; choose a new private path')
    stock = args.stock.read_bytes()
    b = parse(stock)
    image = bytearray(args.image.read_bytes())
    if image[56:60] != ARM64_MAGIC:
        raise SystemExit('IMAGE lacks the arm64 Image header')
    version, entries = dtbh_entries(b['dt'])
    matches = [e for e in entries if e[0] == args.chip]
    if not matches:
        raise SystemExit(f'stock DT has no DTBH entry for chip {args.chip}; refusing')
    for e in matches:
        print(f'DTBH: chip={e[0]} hw_rev={e[3]}..{e[4]}', file=sys.stderr)
    if args.append:
        payload = args.append.read_bytes()
        if payload[:8] != b'SWEETXNU':
            raise SystemExit('--append payload is not a SWEETXNU container')
        image.extend(b'\0' * (-len(image) % 4096))
        image.extend(payload)
    stock_hdr = image_header(b['kernel'])
    if stock_hdr:
        text_offset, _, flags = stock_hdr
        image_size = (len(image) + 0x10000 + 0xFFF) & ~0xFFF
        struct.pack_into('<3Q', image, 8, text_offset, image_size, flags)
    else:
        print('warning: stock kernel header unreadable; keeping IMAGE header', file=sys.stderr)
    ramdisk = args.ramdisk.read_bytes() if args.ramdisk else b['ramdisk']
    if not ramdisk:
        raise SystemExit('empty ramdisk')
    page, align = b['page'], b['align']
    header = bytearray(stock[:page])
    struct.pack_into('<I', header, 8, len(image))
    struct.pack_into('<I', header, 16, len(ramdisk))
    digest = hashlib.sha1()
    for part in (bytes(image), ramdisk, b['second'], b['dt']):
        digest.update(part)
        digest.update(struct.pack('<I', len(part)))
    header[576:596] = digest.digest()
    header[596:608] = b'\0' * 12
    out = bytearray(header)
    for part in (bytes(image), ramdisk, b['second'], b['dt']):
        if part:
            out.extend(part)
            out.extend(b'\0' * (align(len(part)) - len(part)))
    out.extend(b'SEANDROIDENFORCE')
    if args.partition_size and len(out) > args.partition_size:
        raise SystemExit(f'candidate {len(out)} exceeds BOOT partition {args.partition_size}')
    if len(out) >= MAX_BOOT:
        raise SystemExit(f'candidate {len(out)} exceeds the {MAX_BOOT} BOOT ceiling')
    args.output.write_bytes(out)
    print('candidate only; no device write')
    print(f'stock_sha256={hashlib.sha256(stock).hexdigest()}')
    print(f'candidate_sha256={hashlib.sha256(out).hexdigest()}')
    print(f'bytes={len(out)} kernel_addr={b["kernel_addr"]:#x} '
          f'ramdisk_addr={b["ramdisk_addr"]:#x} tags_addr={b["tags_addr"]:#x}')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    info = sub.add_parser('info')
    info.add_argument('stock', type=Path)
    info.set_defaults(func=cmd_info)
    pack = sub.add_parser('pack')
    pack.add_argument('stock', type=Path)
    pack.add_argument('image', type=Path, help='4 KiB Samsung loader Image')
    pack.add_argument('output', type=Path)
    pack.add_argument('--append', type=Path, help='SWEETXNU payload')
    pack.add_argument('--ramdisk', type=Path)
    pack.add_argument('--partition-size', type=int)
    pack.add_argument('--chip', type=int, default=7870)
    pack.set_defaults(func=cmd_pack)
    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
