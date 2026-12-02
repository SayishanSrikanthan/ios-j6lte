#!/usr/bin/env python3
"""Offline check that the J6LTE GPU-stub patch applies."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / 'xnu/patches/0402-j6lte-stub-herolte-gpu.patch'
CONTEXT = [
    'extern "C" volatile uint64_t herolte_screen_off_at;    /* bsd/dev/herolte_gpu.c (0330) */',
    'extern "C" boolean_t mach_timer_coalescing_enabled;    /* osfmk/kern/timer_call.c, sysctl kern.timer_coalescing_enabled */',
    '#endif', '', 'enum {',
]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        subprocess.run(['git', 'init', '-q'], cwd=tree, check=True)
        target = tree / 'iokit/Kernel/arm/SweetFramebuffer.cpp'
        target.parent.mkdir(parents=True)
        lines = ['/* filler */'] * 200
        lines[133:138] = CONTEXT
        target.write_text('\n'.join(lines) + '\n')
        check = subprocess.run(['git', 'apply', '--check', str(PATCH)],
                               cwd=tree, capture_output=True, text=True)
        assert check.returncode == 0, (check.stdout, check.stderr)
        print('test OK: 0402 applies cleanly to the post-donor framebuffer source')


if __name__ == '__main__':
    main()
