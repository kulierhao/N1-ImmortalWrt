#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Build and verify factory archives using ordinary temporary files."""
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path
project=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/'root';boot=Path(tmp)/'boot';root.mkdir();boot.mkdir()
    # Match Flippy's trimmed rootfs, where an unused /opt is absent.
    for name in ['root','etc','bin','sbin','lib','usr','www']:(root/name).mkdir()
    files=['usr/bin/sing-box','usr/sbin/emmc','usr/sbin/n1-install','sbin/firstboot',
           'etc/init.d/n1-hardware','usr/libexec/n1/network-sync.sh','lib/modules/test/kernel/example.ko',
           'usr/libexec/n1/upgrade','usr/libexec/n1/backup','usr/libexec/n1/packages.sh',
           'usr/libexec/n1/mounts.sh','etc/hotplug.d/block/10-mount',
           'usr/share/ucode/luci/template/header.ut','usr/lib/lua/luci/i18n/n1.zh-cn.lmo',
           'www/luci-static/resources/n1/upgrade.js','www/luci-static/resources/ui.js',
           'www/luci-static/resources/view/system/flash.js','etc/n1-build/identity.json','etc/n1-build/upgrade-abi',
           'etc/n1-build/source-commit','etc/n1-build/apk-keys.sha256','usr/share/n1/NOTICE']
    for name in files:
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'factory fixture')
    for name in ['etc/dropbear/dropbear_ed25519_host_key','etc/uhttpd.key','etc/urandom.seed']:
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'must not be inherited')
    for name in ['zImage','uInitrd','dtb/amlogic/meson-gxl-s905d-phicomm-n1.dtb']:
        p=boot/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'\0'*8+bytes.fromhex('00000801'))
    subprocess.run(['bash',str(project/'scripts/create-factory.sh'),str(root),str(boot)],check=True,stdout=subprocess.DEVNULL)
    factory=root/'.factory'
    assert (factory/'boot-mode').read_text().strip()=='0'
    with tarfile.open(factory/'rootfs.tar.gz') as archive:
        names=archive.getnames()
        assert 'usr/bin/sing-box' in names
        assert 'opt' in names and (root/'opt').is_dir()
        assert 'etc/uhttpd.key' not in names
        assert not any(n.startswith('.factory') for n in names)
    subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=factory,check=True,stdout=subprocess.DEVNULL)
    system_paths = {line.split('  ', 1)[1] for line in (factory/'system-files.sha256').read_text().splitlines()}
    assert {'usr/share/ucode/luci/template/header.ut', 'usr/lib/lua/luci/i18n/n1.zh-cn.lmo',
            'www/luci-static/resources/n1/upgrade.js'} <= system_paths
    (factory/'boot.tar.gz').write_bytes(b'corrupt')
    r=subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=factory,capture_output=True)
    assert r.returncode!=0
print('Factory generation, identity exclusion, boot mode and corruption checks passed.')
