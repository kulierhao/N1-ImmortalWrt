#!/usr/bin/env python3
"""Run on the build host, after platform adaptation and before /etc snapshot."""
import hashlib
import json
import os
import shutil
import sys
import subprocess
from pathlib import Path

root, original, project = (Path(p).resolve() for p in sys.argv[1:4])
assert root != Path('/') and original != Path('/')
assert (root / 'etc/ophub-release').is_file(), 'Platform adaptation incomplete'
assert (original / 'sbin/cpuinfo').is_file(), 'ImmortalWrt autocore is missing'

# Keep the reviewed partition/boot/copy implementation, remove optional apps.
subprocess.run([sys.executable, str(project / 'scripts/clean-installer.py'),
                str(root / 'usr/sbin/openwrt-install-amlogic')], check=True)

# Restore exact files supplied by the selected distribution, not a hand-drawn banner.
restored = {}
paths = [
    'etc/banner', 'etc/profile', 'etc/passwd', 'usr/libexec/login.sh',
    'sbin/cpuinfo', 'sbin/tempinfo',
    'usr/share/rpcd/ucode/luci',
    'www/luci-static/resources/view/status/include/10_system.js',
]
for name in paths:
    src, dst = original / name, root / name
    if not src.is_file():
        assert name == 'sbin/tempinfo', f'Distribution file missing: {name}'
        continue  # armsr autocore reports CPU temperature inside cpuinfo.
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink():
        dst.unlink()
    shutil.copy2(src, dst)
    os.chown(dst, 0, 0)
    restored[name] = hashlib.sha256(dst.read_bytes()).hexdigest()

# Remove only the extra login presentation. Keep sysfs, sensors and helper tools.
(root / 'etc/profile.d/30-sysinfo.sh').unlink(missing_ok=True)
for name in ['etc/init.d/amlogic', 'etc/rc.d/S60amlogic']:
    (root / name).unlink(missing_ok=True)
assert not (root / 'usr/share/luci/menu.d/luci-app-amlogic.json').exists()

# Do not expose multi-board choices. Installation still uses upstream internals.
db = root / 'etc/model_database.txt'
rows = [line for line in db.read_text().splitlines()
        if line.split(':', 1)[0].strip() == '101']
assert len(rows) == 1 and 'meson-gxl-s905d-phicomm-n1.dtb' in rows[0]
db.write_text(rows[0] + '\n')

# Enable the preset before first boot (not dependent on uci-defaults timing).
rcd = root / 'etc/rc.d'
rcd.mkdir(exist_ok=True)
for name in ['S18n1-hardware', 'K89n1-hardware']:
    link = rcd / name
    link.unlink(missing_ok=True)
    link.symlink('../init.d/n1-hardware')

# rc.local runs at the end of normal init startup. This indicates boot completion,
# not an Internet/subscription health check. The kernel DTB defaults the LED on.
rc = root / 'etc/rc.local'
source = rc.read_text()
anchor = 'exit 0'
assert source.count(anchor) == 1, 'Unknown rc.local layout'
off = '''# N1: normal system startup has reached rc.local.
if [ -d /sys/class/leds/n1:white:status ]; then
    echo none > /sys/class/leds/n1:white:status/trigger
    echo 0 > /sys/class/leds/n1:white:status/brightness
fi
'''
rc.write_text(source.replace(anchor, off + anchor))

# Retain all real installation, update, backup and recovery dependencies for v0.1.
# No LuCI system upgrade compatibility is implied by this disk-image format.
report = {
    'distribution_files_sha256': restored,
    'ssh_extra_status': False,
    'amlogic_luci': False,
    'install_model_id': 101,
    'installer_optional_app_setup': False,
    'logo_ready_condition': 'normal init reached rc.local; not proxy health',
    'runtime_tested': False,
}
(root / 'etc/n1-build/native-audit.json').write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + '\n')
(project / 'dist/native-audit.json').write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + '\n')
print('Native presentation restored; N1 platform dependencies retained.')
