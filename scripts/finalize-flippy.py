#!/usr/bin/env python3
"""Minimal N1 adaptation after Flippy core packaging, before the factory snapshot."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

root, boot, packit = (Path(p).resolve() for p in sys.argv[1:4])
uuid = sys.argv[4]
project = Path(os.environ['N1_PROJECT']).resolve()
original = project / '.work/immortalwrt/rootfs-audit'
assert root != Path('/') and boot != Path('/')
assert (root / 'etc/config/homeproxy').is_file()
assert (boot / 'dtb/amlogic/meson-gxl-s905d-phicomm-n1.dtb').is_file()
(root / 'etc/n1-build/upgrade-abi').write_text('1\n')

def copy(src, target, executable=False):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        target.unlink()
    shutil.copy2(src, target)
    if executable:
        target.chmod(0o755)
    os.chown(target, 0, 0)

# Only needed maintenance/hardware helpers; do not invoke copy_supplement_files.
for src, dst in {
    'openwrt-install-amlogic': 'usr/sbin/openwrt-install-amlogic',
    'openwrt-update-amlogic': 'usr/sbin/openwrt-update-amlogic',
    'openwrt-backup': 'usr/sbin/openwrt-backup',
    'openwrt-ddbr': 'usr/sbin/openwrt-ddbr',
    'balethirq.pl': 'usr/sbin/balethirq.pl',
}.items():
    copy(packit / 'files' / src, root / dst, True)
subprocess.run([sys.executable, str(project / 'scripts/clean-backup.py'),
                str(root / 'usr/sbin/openwrt-backup')], check=True)
copy(packit / 'files/s905d/balance_irq' , root / 'etc/balance_irq')
copy(project / 'files/common/sbin/firstboot', root / 'sbin/firstboot', True)
# Clean installation uses the read-only factory /etc snapshot created below.
subprocess.run([sys.executable, str(project / 'scripts/clean-installer.py'),
                str(root / 'usr/sbin/openwrt-install-amlogic')], check=True)
subprocess.run([sys.executable, str(project / 'scripts/clean-updater.py'),
                str(root / 'usr/sbin/openwrt-update-amlogic')], check=True)

# Use the same image-header decision as upstream, not a kernel-version guess.
boot_header = (boot / 'zImage').read_bytes()[8:12]
k510 = 0 if boot_header == bytes.fromhex('00000801') else 1
# All four packages are pinned together; the device has a single N1 model entry.
model = '11:Phicomm N1:s905d:meson-gxl-s905d-phicomm-n1.dtb:u-boot-n1.bin:NA:/lib/u-boot/u-boot-2015-phicomm-n1.bin:4C,2GB,1Gb\n'
(root / 'etc/model_database.txt').write_text(model)
(root / 'etc/flippy-openwrt-release').write_text(
    "PLATFORM='amlogic'\nSOC='s905d'\nBOARD='n1'\n"
    f"KERNEL_VERSION='6.12.117-flippy-95+o'\nK510='{k510}'\nKERNEL_TAGS='flippy'\n"
    "KERNEL_BRANCHES='mainline:all:>=:5.4'\nUBOOT_OVERLOAD='u-boot-n1.bin'\n")
assert uuid in (root / 'etc/fstab').read_text()
assert uuid in (boot / 'uEnv.txt').read_text()
# Keep only N1 overloads on BOOT and the reviewed vendor candidate in /lib/u-boot.
for f in boot.glob('u-boot-*.bin'):
    if f.name != 'u-boot-n1.bin':
        f.unlink()
if k510 == 1:
    assert (boot / 'u-boot.ext').read_bytes() == (boot / 'u-boot-n1.bin').read_bytes()
else:
    assert not (boot / 'u-boot.ext').exists(), 'Unexpected overload for direct-boot image'
assert hashlib.sha256((boot / 'u-boot-n1.bin').read_bytes()).hexdigest() == '5094d8144688c5fc20424497afb11b04187c9efdf8adf95cd2a9fbbd951b8cfc'
assert hashlib.sha256((root / 'lib/u-boot/u-boot-2015-phicomm-n1.bin').read_bytes()).hexdigest() == 'e8a5d40e7bf76e3f5fcbdfc7f6e65ff1a57b302bcf174a116a2cb9322d88bef9'

# Same hardware hook on netifd reload and normal startup. No second IRQ policy.
for name in ['etc/rc.local', 'etc/rc.local.orig']:
    rc = root / name
    if not rc.is_file():
        continue
    s = rc.read_text()
    assert s.count('exit 0') == 1, f'Unknown rc.local layout: {name}'
    tail = '''# N1 platform settings; keep one shared steering policy.
+/usr/libexec/n1/network-sync.sh
+/usr/libexec/platform/packet-steering.sh >/dev/null 2>&1
+# End of ordinary init startup, not a proxy/Internet health indication.
+if [ -d /sys/class/leds/n1:white:status ]; then
+    echo none > /sys/class/leds/n1:white:status/trigger
+    echo 0 > /sys/class/leds/n1:white:status/brightness
+fi
+'''.replace('\n+', '\n')
    rc.write_text(s.replace('exit 0', tail + 'exit 0'))
rcd = root / 'etc/rc.d'
rcd.mkdir(exist_ok=True)
for name in ['S18n1-hardware', 'K89n1-hardware']:
    f = rcd / name
    f.unlink(missing_ok=True)
    f.symlink_to('../init.d/n1-hardware')

# Backup list comes from upstream, plus real HomeProxy user data. No app installation.
s = (root / 'usr/sbin/openwrt-backup').read_text()
match = re.findall(r"BACKUP_LIST='(.*?)'", s, re.S)
assert len(match) == 1
keep = match[0].replace(chr(92), '').split()
keep += ['./etc/homeproxy/certs/', './etc/homeproxy/ruleset/',
         './etc/homeproxy/resources/direct_list.txt', './etc/homeproxy/resources/proxy_list.txt',
         './etc/sysctl.d/100-n1-lan.conf']
(root / 'etc/amlogic_backup_list.conf').write_text(''.join(x + '\n' for x in dict.fromkeys(keep)))

# All original presentation and LuCI sensor code must remain byte-for-byte unchanged.
restored = {}
for name in ['etc/banner', 'etc/profile', 'etc/passwd', 'usr/libexec/login.sh',
             'sbin/cpuinfo', 'usr/share/rpcd/ucode/luci',
             'www/luci-static/resources/view/status/include/10_system.js']:
    assert (root / name).read_bytes() == (original / name).read_bytes(), f'Original file changed: {name}'
    restored[name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
assert not (root / 'etc/profile.d/30-sysinfo.sh').exists()
assert not (root / 'etc/config/turboacc').exists()
assert not (root / 'etc/docker/daemon.json').exists()
assert 'docker' not in (root / 'etc/first_run.sh').read_text().lower()
# Initial reset state uses an empty distro root password. Runtime passwords are never logged.
assert (root / 'etc/shadow').read_text().splitlines()[0].split(':')[1] == ''
report = {'distribution_files_sha256': restored, 'packager': 'unifreq/openwrt_packit',
          'install_model_id': 11, 'installer_optional_app_setup': False,
          'install_default': 'factory system and boot files; preserve existing eMMC bootloader',
          'factory_install': True, 'runtime_tested': False}
(root / 'etc/n1-build/native-audit.json').write_text(json.dumps(report, indent=2) + '\n')
(project / 'dist/native-audit.json').write_text(json.dumps(report, indent=2) + '\n')
# Record only hashes and source identifiers; no private credentials.
for command in ['openwrt-install-amlogic', 'openwrt-update-amlogic', 'openwrt-backup']:
    subprocess.run(['bash', '-n', str(root / 'usr/sbin' / command)], check=True)
print('N1-only maintenance, stock presentation and clean boot expansion finalized.')
