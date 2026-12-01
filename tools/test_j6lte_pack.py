#!/usr/bin/env python3
"""Offline regression test for j6lte-pack-boot.py (no device, no flashing)."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from test_j6lte_preflight import synthetic_boot

TOOL = Path(__file__).with_name('j6lte-pack-boot.py')


def fake_image():
    image = bytearray(4096)
    image[56:60] = b'ARMd'
    struct.pack_into('<3Q', image, 8, 0x80000, 0, 0)  # text_offset, size, flags
    return bytes(image)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        boot = root / 'stock.img'
        boot.write_bytes(synthetic_boot())
        image = root / 'loader.bin'
        image.write_bytes(fake_image())
        payload = root / 'payload.bin'
        payload.write_bytes(b'SWEETXNU' + bytes(1024))

        info = subprocess.run([sys.executable, str(TOOL), 'info', str(boot)],
                              capture_output=True, text=True, check=True)
        assert 'DTBH version=2' in info.stdout and 'chip=7870' in info.stdout, info.stdout

        out = root / 'candidate.img'
        packed = subprocess.run(
            [sys.executable, str(TOOL), 'pack', str(boot), str(image), str(out),
             '--append', str(payload), '--partition-size', str(32 * 1024 * 1024)],
            capture_output=True, text=True)
        assert packed.returncode == 0, (packed.stdout, packed.stderr)
        assert 'no device write' in packed.stdout
        expected = f'candidate_sha256={hashlib.sha256(out.read_bytes()).hexdigest()}'
        assert expected in packed.stdout, packed.stdout
        candidate = out.read_bytes()
        assert candidate[:8] == b'ANDROID!'
        assert candidate.endswith(b'SEANDROIDENFORCE')
        kernel_size = struct.unpack_from('<I', candidate, 8)[0]
        assert kernel_size > len(fake_image()), kernel_size
        # A second pack must refuse to overwrite.
        again = subprocess.run([sys.executable, str(TOOL), 'pack', str(boot),
                                str(image), str(out)], capture_output=True, text=True)
        assert again.returncode != 0 and 'output exists' in again.stderr, again.stderr
    print('test OK: BOOT info/pack, DTBH chip check, digest and overwrite guard')


if __name__ == '__main__':
    main()
