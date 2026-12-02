#!/usr/bin/env python3
"""Run all offline J6LTE checks. No device, no network, no flashing."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = [
    'j6lte-preflight.py --self-test',
    'test_j6lte_preflight.py',
    'test_j6lte_pack.py',
    'test_j6lte_patch.py',
    'test_j6lte_patch_0401.py',
    'test_j6lte_patch_0402.py',
    'test_j6lte_adt.py',
]


def main():
    for command in TESTS:
        print(f'--- {command}')
        completed = subprocess.run([sys.executable, command.split()[0]] +
                                   command.split()[1:], cwd=HERE,
                                   capture_output=True, text=True)
        if completed.stdout:
            print(completed.stdout.rstrip())
        if completed.returncode != 0:
            print(completed.stderr, file=sys.stderr)
            raise SystemExit(f'FAILED: {command}')
    print('all J6LTE offline checks passed')


if __name__ == '__main__':
    main()
