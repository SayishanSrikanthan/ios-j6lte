#!/usr/bin/env python3
"""Offline check that the J6LTE board patch applies to the post-donor tree.

Builds a minimal fixture with the exact context left by the herolte patch
series and runs `git apply --check` on 0400. No device, no network.
"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
PATCH = ROOT / 'xnu/patches/0400-j6lte-board-target.patch'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        subprocess.run(['git', 'init', '-q'], cwd=tree, check=True)
        write(tree / 'bsd/conf/Makefile.template', '\n'.join([
            'CFLAGS+= -include meta_features.h -DDRIVER_PRIVATE \\',
            'SFLAGS+= -include meta_features.h',
            '',
            '# This provider is built into SWEET; other boards use their normal kext.',
            'ifneq ($(filter $(CURRENT_MACHINE_CONFIG),SWEET A5XELTE HEROLTE),)',
            'SWEET_PTHREAD_ROOT = $(SRCROOT)/bsd/pthread/sweet_libpthread',
            'SWEET_PTHREAD_INC = -I$(SWEET_PTHREAD_ROOT) -I$(SWEET_PTHREAD_ROOT)/private -I$(SWEET_PTHREAD_ROOT)/include',
            'sweet_pthread_init.o_INCFLAGS = $(SWEET_PTHREAD_INC)',
            '',
        ]))
        write(tree / 'libkern/conf/Makefile.template', '\n'.join([
            'CFLAGS+= -include meta_features.h -DLIBKERN_KERNEL_PRIVATE -DOSALLOCDEBUG=1',
            'SFLAGS+= -include meta_features.h',
            '',
            'ifneq ($(filter $(CURRENT_MACHINE_CONFIG),SWEET A5XELTE HEROLTE),)',
            'SWEET_AES_ROOT = $(SRCROOT)/libkern/crypto/sweet_bearssl',
            'SWEET_AES_INC = -I$(SWEET_AES_ROOT)/inc -I$(SWEET_AES_ROOT)/src',
            'sweet_aes.o_INCFLAGS = $(SWEET_AES_INC)',
            '',
        ]))
        lines = ['# filler'] * 400
        def place(lineno, block):
            for offset, text in enumerate(block):
                lines[lineno - 1 + offset] = text
        place(29, [
            'SUPPORTED_ARM64_MACHINE_CONFIGS = NONE',
            'else ifneq ($(findstring _host,$(RC_ProjectName)),)',
            'SUPPORTED_ARM64_MACHINE_CONFIGS = NONE',
            'else',
            'SUPPORTED_ARM64_MACHINE_CONFIGS = BCM2837 T6000 T8101 T8103 VMAPPLE SWEET A5XELTE HEROLTE',
            '',
            'endif',
            '',
        ])
        place(63, [
            'MACHINE_FLAGS_ARM64_SWEET = -DARM64_BOARD_CONFIG_SWEET                -march=armv8.2-a+crypto',
            'MACHINE_FLAGS_ARM64_A5XELTE = -DARM64_BOARD_CONFIG_A5XELTE            -mcpu=cortex-a53 -march=armv8-a+crypto',
            '# Galaxy S7 (Exynos 8890) boots on a Cortex-A53 and reuses the A5XELTE port.',
            'MACHINE_FLAGS_ARM64_HEROLTE = -DARM64_BOARD_CONFIG_A5XELTE -DARM64_BOARD_CONFIG_HEROLTE -mcpu=cortex-a53 -march=armv8-a+crypto',
            '',
            '',
            '#',
        ])
        place(262, [
            'export ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG := $(shell echo $(CURRENT_ARCH_CONFIG) | tr A-Z a-z)',
            'ifneq ($(filter arm64,$(ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG)),)',
            '# These generic ARMv8 targets do not use Apple\'s arm64e pointer authentication.',
            'ifeq ($(filter $(CURRENT_MACHINE_CONFIG),SWEET A5XELTE HEROLTE),)',
            'export ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG := arm64e',
            'endif',
            'endif',
        ])
        place(341, [
            '# Exynos7580 uses 4 KiB pages: TTBR1 has a 39-bit range. The macOS',
            '# ARM_LARGE_MEMORY link address at -2 TiB is outside that range. Keep this',
            '# board inside the existing compact kernel VA layout instead.',
            'ifneq ($(filter $(CURRENT_MACHINE_CONFIG),A5XELTE HEROLTE),)',
            'LARGE_MEMORY_DEFINE=-UARM_LARGE_MEMORY',
            'ARM64_PLKSEG_ADDR  =0xfffffff004004000',
            'ARM64_LINK_ADDR    =0xfffffff007004000',
        ])
        write(tree / 'makedefs/MakeInc.def', '\n'.join(lines) + '\n')
        # Exact post-0200..0345 content from the CI build-tree artifact.
        write(tree / 'pexpert/pexpert/arm64/A5XELTE.h', '\n'.join([
            '/* Samsung Galaxy A5 (2016), SM-A510F: Exynos 7580, Cortex-A53. */',
            '#ifndef _PEXPERT_ARM64_A5XELTE_H', '#define _PEXPERT_ARM64_A5XELTE_H', '',
            '#define NO_MONITOR                    1', '#define NO_ECORE                      1',
            '', '#define A5XELTE                       1',
            '/* Reuse donor\'s SoC-neutral early services until their guards are renamed. */',
            '#define SWEET                         1', '',
            '/* Firmware scanout buffer and the earliest XNU marker (physical). */',
            '#if defined(ARM64_BOARD_CONFIG_HEROLTE)',
            '/* Galaxy S7 SM-G930F: S-Boot leaves DECON_F scanning out this buffer. */',
            '#define HEROLTE                       1',
            '/* Logical 0..3: Cortex-A53 "Apollo" MPIDR 0x100..0x103 (boot cluster);',
            ' * 4..7: Mongoose MPIDR 0x0..0x3. All started with PSCI CPU_ON. */',
            '#define SWEET_SMP_MAX_CPUS            8',
            '#define A5XELTE_FB_PA                 0xe2a00000',
            '#define A5XELTE_MARKER_PA             0x8ffff100',
            '#define A5XELTE_BOOT_MPIDR            0x100',
            '#else',
            '#define SWEET_SMP_MAX_CPUS            1',
            '#define A5XELTE_FB_PA                 0x67000000',
            '#define A5XELTE_MARKER_PA             0x469ff100',
            '#define A5XELTE_BOOT_MPIDR            0x0',
            '#endif', '', '#define ARM_ARCH_TIMER', '', '#endif', '',
        ]))
        # Exact lines 1..22 from the CI build-tree artifact.
        makefile = (ROOT / 'out/ctxt/xnu/pexpert/pexpert/arm64/Makefile')
        if makefile.exists():
            content = '\n'.join(makefile.read_text().splitlines()[:22]) + '\n'
        else:
            content = '\n'.join([
                'export MakeInc_cmd=$(SRCROOT)/makedefs/MakeInc.cmd',
                'export MakeInc_def=$(SRCROOT)/makedefs/MakeInc.def',
                'export MakeInc_rule=$(SRCROOT)/makedefs/MakeInc.rule',
                'export MakeInc_dir=$(SRCROOT)/makedefs/MakeInc.dir', '',
                'include $(MakeInc_cmd)', 'include $(MakeInc_def)', '',
                'PRIVATE_DATAFILES = boot.h', '',
                'PRIVATE_KERNELFILES = \\', '\tAIC.h \\',
                '\tapple_arm64_common.h \\', '\tapple_arm64_regs.h \\',
                '\tvhe_disable.h \\', '\tboard_config.h \\', '\tboot.h \\',
                '\tH13.h \\', '\tVMAPPLE.h \\', '\tBCM2837.h \\',
                '\tSWEET.h \\', '\tA5XELTE.h', '',
            ])
        write(tree / 'pexpert/pexpert/arm64/Makefile', content)
        check = subprocess.run(['git', 'apply', '--check', str(PATCH)],
                               cwd=tree, capture_output=True, text=True)
        assert check.returncode == 0, (check.stdout, check.stderr)

        # Simulate the CI injection and re-check the patch.
        text = PATCH.read_text(encoding='utf-8')
        marker = '+/* J6LTE_CONFIG_DEFINES */'
        assert marker in text
        values = [
            ('J6LTE_DRAM_BASE', '0x90000000'), ('J6LTE_DRAM_SIZE', '0x20000000'),
            ('J6LTE_INITRD_BASE', '0x43000000'), ('J6LTE_INITRD_SIZE', '0xab8054'),
            ('J6LTE_FB_PA', '0x67000000'), ('J6LTE_FB_WIDTH', '720'),
            ('J6LTE_FB_HEIGHT', '1480'), ('J6LTE_MARKER_PA', '0x46f9f000'),
            ('J6LTE_FB_STRIDE', '0xb40'), ('J6LTE_FB_BLOCKS', '3'),
        ]
        defines = '\n'.join('+#define %s %s' % kv for kv in values)
        text = text.replace(marker, defines)
        text = text.replace('@@ -10,6 +10,21 @@',
                            '@@ -10,6 +10,%d @@' % (21 + len(values) - 1))
        injected = tree / '0400-injected.patch'
        injected.write_text(text, encoding='utf-8')
        check = subprocess.run(['git', 'apply', '--check', str(injected)],
                               cwd=tree, capture_output=True, text=True)
        assert check.returncode == 0, (check.stdout, check.stderr)
        print('test OK: 0400 applies cleanly, with and without CI value injection')


if __name__ == '__main__':
    main()
