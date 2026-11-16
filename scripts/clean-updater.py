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
# Required copies and snapshots must fail before the boot partition is replaced.
s = p.read_text()
assert s.startswith('#!/bin/bash\n')
s = s.replace('#!/bin/bash\n', '#!/bin/bash\nset -o pipefail\n', 1)
for old, new in {
    '    (cd ${P2} && tar cf - ${src}) | tar xf -':
    '    (cd ${P2} && tar cf - ${src}) | tar xf - || error_msg "升级系统文件复制失败"',
    '    tar xzf ${NEW_ROOT_MP}/.reserved/openwrt_config.tar.gz':
    '    tar xzf ${NEW_ROOT_MP}/.reserved/openwrt_config.tar.gz || error_msg "升级配置恢复失败"',
    '(cd ${P1} && tar cf - .) | tar xf - 2>/dev/null':
    '(cd ${P1} && tar cf - .) | tar xf - || error_msg "升级启动文件复制失败"',
    'btrfs subvolume snapshot -r etc .snapshots/etc-000':
    'btrfs subvolume snapshot -r etc .snapshots/etc-000 || error_msg "升级初始快照创建失败"',
    'btrfs subvolume snapshot -r etc .snapshots/etc-001':
    'btrfs subvolume snapshot -r etc .snapshots/etc-001 || error_msg "升级配置快照创建失败"',
}.items():
    assert s.count(old) == 1, old
    s = s.replace(old, new)
# Back up only existing optional paths, check tar status, and never use eval.
helper = '''n1_backup_config() {
    local output="$1" pattern path
    local -a paths=()
    for pattern in $BACKUP_LIST; do
        while IFS= read -r path; do
            [[ -e "$path" || -L "$path" ]] && paths+=("$path")
        done < <(compgen -G "$pattern" || true)
    done
    [[ ${#paths[@]} -gt 0 ]] || error_msg "没有可备份的配置"
    tar czpf "$output" -- "${paths[@]}" || error_msg "升级配置备份失败"
    tar tzf "$output" >/dev/null || error_msg "升级配置备份不完整"
}

'''
s = s.replace('set -o pipefail\n', 'set -o pipefail\n' + helper, 1)
import re
s, count = re.subn(r'eval tar czf ([^\n ]+) "\$\{BACKUP_LIST\}" 2>/dev/null', r'n1_backup_config "\1"', s)
assert count >= 1, 'Unknown updater backup layout'
p.write_text(s)
