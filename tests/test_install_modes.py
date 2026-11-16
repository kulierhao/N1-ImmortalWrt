#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Exercise factory extraction and bootloader guards without disk access."""
import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
project = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('clean_installer', project/'scripts/clean-installer.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
source = Path(sys.argv[1]).read_text(); sys.argv = [sys.argv[0]]

class FactoryInstall(unittest.TestCase):
    def test_factory_extraction(self):
        cleaned=module.clean(source)
        a=cleaned.index('        echo "正在安装出厂系统文件')
        b=cleaned.index('        echo "Copy complete."',a)
        block=cleaned[a:b]
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); factory=base/'factory'; target=base/'target'
            factory.mkdir(); target.mkdir()
            for name in ['root','etc','bin','sbin','lib','opt','usr','www']:
                (factory/name).mkdir()
            (factory/'etc/shadow').write_text('root::0:0:99999:7:::\n')
            (factory/'etc/rc.local.orig').write_text('#!/bin/sh\nexit 0\n')
            (factory/'etc/first_run.sh').write_text('USB expansion')
            (factory/'etc/part_size').write_text('USB sizes')
            (factory/'usr/factory-file').write_text('factory')
            archive=base/'rootfs.tar.gz'
            with tarfile.open(archive,'w:gz') as tar:
                for p in factory.iterdir(): tar.add(p,arcname=p.name)
            # Live files must never be consulted, including boot files and /usr.
            live=base/'live'; (live/'usr').mkdir(parents=True)
            (live/'usr/user-installed-file').write_text('must not migrate')
            block=block.replace('/.factory/rootfs.tar.gz',str(archive))
            import hashlib
            checks=base/'system-files.sha256'
            checks.write_text(hashlib.sha256((factory/'usr/factory-file').read_bytes()).hexdigest()+'  usr/factory-file\n')
            block=block.replace('/.factory/system-files.sha256',str(checks))
            subprocess.run(['bash','-e','-o','pipefail','-c',
                'error_msg() { echo "$*" >&2; exit 1; };\n'+block],cwd=target,check=True,stdout=subprocess.DEVNULL)
            self.assertEqual((target/'etc/shadow').read_text().split(':')[1],'')
            self.assertTrue((target/'usr/factory-file').exists())
            self.assertFalse((target/'usr/user-installed-file').exists())
            self.assertFalse((target/'etc/first_run.sh').exists())
            self.assertFalse((target/'etc/part_size').exists())
            self.assertTrue((target/'etc/rc.local').exists())
            self.assertNotIn('(cd /boot &&',cleaned)
            self.assertIn('tar -xzpf /.factory/boot.tar.gz',cleaned)
            archive.write_bytes(b'corrupt')
            failed=subprocess.run(['bash','-c','error_msg() { exit 1; };\n'+block],cwd=target,capture_output=True)
            self.assertNotEqual(failed.returncode,0)

    def test_bootloader_preservation_guard(self):
        cleaned=module.clean(source)
        a=cleaned.index('# N1: preserve existing eMMC bootloader by default.')
        b=cleaned.index('# backup old bootloader',a)
        guard=cleaned[a:b]+'\nprintf "%s" "$ANDROID_UBOOT"\n'
        for option,expected in [('0',''),('1','/candidate/n1.bin')]:
            output=subprocess.check_output(['bash','-c',guard],env={**os.environ,
                'N1_WRITE_VENDOR_BOOTLOADER':option,'ANDROID_UBOOT':'/candidate/n1.bin'})
            self.assertEqual(output.decode(),expected)

unittest.main()
