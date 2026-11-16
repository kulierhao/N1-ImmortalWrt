#!/usr/bin/env python3
"""Drop optional app provisioning, preserving the pinned updater's disk algorithm."""
from pathlib import Path
import sys

p = Path(sys.argv[1])
s = p.read_text()
def span(start, end):
    global s
    assert s.count(start) == 1 and s.count(end) == 1, (start, end)
    a, b = s.index(start), s.index(end)
    assert a < b
    s = s[:a] + s[b:]

span('# Prepare the dockerman config file\n', '#update version prompt\n')
span('# if not backup, then force rewrite the etc/docker/daemon.json\n', 'cat >./etc/fstab <<EOF\n')
span('[ -d /mnt/${EMMC_NAME}${PARTITION_NAME}4/docker ]', '#rm -f /mnt/${NEW_ROOT_NAME}/usr/sbin/openwrt-install-amlogic\n')
span('rm -f ./etc/bench.log\n', "sed -e 's/ttyAMA0/ttyAML0/'")
span('if [ -x ./usr/sbin/balethirq.pl ]; then\n', 'chmod 755 ./etc/rc.local*\n')
s = s.replace('chmod 755 ./etc/rc.local*\n', 'chmod 755 ./etc/rc.local\n')
# Restore the new image's finalized startup, not a restored legacy rc.local.
anchor = 'rm -f "./etc/rc.local.orig" "./etc/first_run.sh" "./etc/part_size"\n'
assert s.count(anchor) == 1
s = s.replace(anchor, '''if [ -f .snapshots/etc-000/rc.local.orig ]; then
    cp -f .snapshots/etc-000/rc.local.orig ./etc/rc.local
fi
''' + anchor)
# Retaining user configuration must not replay our first-install network preset.
anchor = '    echo "Restore configuration information complete."\n'
assert s.count(anchor) == 1
s = s.replace(anchor, '''    rm -f ./etc/uci-defaults/zz-spadesv-n1
''' + anchor)
# Remove standalone optional app lines left outside the larger blocks.
s = '\n'.join(l for l in s.splitlines() if 'docker' not in l.lower()) + '\n'
assert 'adguard' not in s.lower()
anchor = '#Mainline U-BOOT detection\n'
assert s.count(anchor) == 1
s = s.replace(anchor, '''# N1 upgrades preserve the existing bootloader.
AUTO_MAINLINE_UBOOT=no
MAINLINE_UBOOT=""
ANDROID_UBOOT=""
''' + anchor)
s = s.replace('losetup -D', 'losetup -d "${LOOP_DEV}"')
p.write_text(s)
