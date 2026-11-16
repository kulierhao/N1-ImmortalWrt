#!/usr/bin/env python3
"""Exercise the actual installer copy loop on temporary files, never a disk."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

project = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('clean_installer', project / 'scripts/clean-installer.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
source = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else None
# unittest owns its arguments after reading the selected pinned installer.
sys.argv = [sys.argv[0]]

class InstallationModes(unittest.TestCase):
    def test_real_copy_loop(self):
        self.assertIsNotNone(source, 'Pass the pinned upstream installer path')
        cleaned = module.clean(source)
        start = cleaned.index('        COPY_SRC=')
        end = cleaned.index('        echo "Copy complete."', start)
        loop = cleaned[start:end]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            live, factory = base / 'live', base / 'factory'
            for name in ['root', 'etc', 'bin', 'sbin', 'lib', 'opt', 'usr', 'www']:
                (live / name).mkdir(parents=True)
            factory.mkdir()
            (live / 'etc/shadow').write_text('root:TEST-HASH:0:0:99999:7:::\n')
            (factory / 'shadow').write_text('root::0:0:99999:7:::\n')
            (live / 'etc/custom-setting').write_text('USB user configuration')
            (factory / 'factory-setting').write_text('distribution defaults')
            (live / 'root/.ash_history').write_text('private test history')
            (live / 'root/BackupOldBootloader.img').write_bytes(b'FAKE BACKUP')
            loop = loop.replace('cd /.snapshots/etc-000', 'cd "$FACTORY"')
            loop = loop.replace('cp -a /root/BackupOldBootloader.img', 'cp -a "$LIVE/root/BackupOldBootloader.img"')
            loop = loop.replace('cd / &&', 'cd "$LIVE" &&')
            for mode in ['migrate', 'fresh']:
                target = base / mode
                target.mkdir()
                (target / 'etc').mkdir()
                (target / 'root').mkdir()
                subprocess.run(['bash', '-e', '-o', 'pipefail', '-c',
                                'error_msg() { echo "$*" >&2; exit 1; };\n' + loop],
                               cwd=target,
                               env={**os.environ, 'N1_INSTALL_MODE': mode,
                                    'LIVE': str(live), 'FACTORY': str(factory)},
                               check=True, stdout=subprocess.DEVNULL)
                if mode == 'fresh':
                    self.assertEqual((target / 'etc/shadow').read_text().split(':')[1], '')
                    self.assertFalse((target / 'etc/custom-setting').exists())
                    self.assertTrue((target / 'etc/factory-setting').exists())
                    self.assertFalse((target / 'root/.ash_history').exists())
                else:
                    self.assertEqual((target / 'etc/shadow').read_text().split(':')[1], 'TEST-HASH')
                    self.assertTrue((target / 'etc/custom-setting').exists())
                self.assertEqual((target / 'root/BackupOldBootloader.img').read_bytes(), b'FAKE BACKUP')

    def test_bootloader_preservation_guard(self):
        cleaned = module.clean(source)
        a = cleaned.index('# N1: preserve existing eMMC bootloader by default.')
        b = cleaned.index('# backup old bootloader', a)
        guard = cleaned[a:b] + '\nprintf "%s" "$ANDROID_UBOOT"\n'
        for option, expected in [('0', ''), ('1', '/candidate/n1.bin')]:
            output = subprocess.check_output(['bash', '-c', guard],
                env={**os.environ, 'N1_WRITE_VENDOR_BOOTLOADER': option,
                     'ANDROID_UBOOT': '/candidate/n1.bin'})
            self.assertEqual(output.decode(), expected)

unittest.main()
