#!/usr/bin/env python3
"""Print the Mach-O symbol nearest a kernel virtual address."""
import struct
import sys
from pathlib import Path

LC_SYMTAB = 0x2
N_STAB = 0xE0
N_TYPE = 0x0E
N_SECT = 0x0E


def main():
    path = Path(sys.argv[1])
    target = int(sys.argv[2], 0)
    data = path.read_bytes()
    magic, cputype, cpusub, filetype, ncmds, sizeofcmds, flags, reserved = \
        struct.unpack_from('<IiiIIIII', data, 0)
    if magic != 0xfeedfacf:
        raise SystemExit('not a 64-bit Mach-O')
    pos = 32
    symoff = stroff = nsyms = strsize = None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', data, pos)
        if cmd == LC_SYMTAB:
            symoff, nsyms, stroff, strsize = struct.unpack_from('<IIII', data, pos + 8)
            break
        pos += cmdsize
    if symoff is None:
        raise SystemExit('no LC_SYMTAB')
    best = (0, '')
    for i in range(nsyms):
        strx, ntype, sect, desc, value = struct.unpack_from('<IBBHQ', data, symoff + i * 16)
        if ntype & N_STAB or (ntype & N_TYPE) != N_SECT or value == 0:
            continue
        name = data[stroff + strx:data.find(b'\0', stroff + strx)]
        name = name.decode('utf-8', 'replace')
        if value <= target and value > best[0]:
            best = (value, name)
    print(f'{target:#x} -> {best[1]} ({best[0]:#x}, offset {target - best[0]:#x})')


if __name__ == '__main__':
    main()
