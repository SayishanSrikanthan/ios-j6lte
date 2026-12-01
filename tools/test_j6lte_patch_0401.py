#!/usr/bin/env python3
"""Offline check that the A5-input disable patch applies cleanly."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / 'xnu/patches/0401-j6lte-disable-a5-input.patch'


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        subprocess.run(['git', 'init', '-q'], cwd=tree, check=True)
        (tree / 'bsd/dev').mkdir(parents=True)
        keys = ['/* filler */'] * 200
        keys[96:101] = [
            'void', 'a5xelte_keys_init(void)', '{',
            '\tthread_t thread;', '\tint enabled = 1;',
            '\tif (a5_keys_started) {', '\t\treturn;', '\t}',
        ]
        (tree / 'bsd/dev/a5xelte_keys.c').write_text('\n'.join(keys) + '\n')
        touch = ['/* filler */'] * 200
        touch[70:76] = [
            'void', 'a5xelte_touch_probe(void)', '{',
            '\tint enabled = 1;', '\tint log_contacts = 0;',
            '\tint bus_trial = 0;',
        ]
        (tree / 'bsd/dev/a5xelte_touch.c').write_text('\n'.join(touch) + '\n')
        check = subprocess.run(['git', 'apply', '--check', str(PATCH)],
                               cwd=tree, capture_output=True, text=True)
        assert check.returncode == 0, (check.stdout, check.stderr)
        print('test OK: 0401 applies cleanly to the post-donor input drivers')


if __name__ == '__main__':
    main()
