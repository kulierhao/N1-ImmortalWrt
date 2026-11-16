#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run as root on the build host. Mount the newly built file read-only.
set -Eeuo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$project/scripts/lib.sh"
image=${1:?Pass the packaged N1 .img.gz}
temp=$(mktemp -d)
loop=''
cleanup() {
    mountpoint -q "$temp/root" && umount "$temp/root" || true
    mountpoint -q "$temp/boot" && umount "$temp/boot" || true
    [[ -z "$loop" ]] || losetup -d "$loop"
    rm -rf -- "$temp"
}
trap cleanup EXIT
gzip -dc "$image" > "$temp/n1.img"
loop=$(losetup --read-only --partscan --find --show "$temp/n1.img")
mkdir "$temp/root" "$temp/boot"
if ! mount -t btrfs -o ro,rescue=nologreplay,subvolid=5 "${loop}p2" "$temp/root"; then
    echo 'Read-only image mount failed. Partition and kernel diagnostics follow:' >&2
    lsblk -f "$loop" >&2 || true
    blkid "${loop}p1" "${loop}p2" >&2 || true
    btrfs inspect-internal dump-super "${loop}p2" >&2 || true
    dmesg | tail -n 45 >&2 || true
    exit 1
fi
mount -o ro "${loop}p1" "$temp/boot"
root="$temp/root"
# The USB installer must use verified factory content, not the live USB root.
(cd "$root/.factory"; sha256sum -c SHA256SUMS)
tar -tzf "$root/.factory/rootfs.tar.gz" >/dev/null
tar -tzf "$root/.factory/boot.tar.gz" >/dev/null
python3 - "$root" "$project/dist/release/immortalwrt-n1-upgrade.tar" <<'PYUPGRADE'
import hashlib, json, sys, tarfile
from pathlib import Path
root = Path(sys.argv[1])
payloads = {'rootfs.tar.gz', 'boot.tar.gz', 'boot-mode', 'system-files.sha256', 'boot-files.sha256'}
with tarfile.open(sys.argv[2]) as archive:
    members = archive.getmembers()
    assert len(members) == 7 and all(m.isfile() for m in members)
    assert {m.name for m in members} == payloads | {'metadata.json', 'SHA256SUMS'}
    meta = json.load(archive.extractfile('metadata.json'))
    assert meta['project'] == 'spadesv/N1-ImmortalWrt' and meta['board'] == 'phicomm,n1'
    assert meta['format'] == 1 and meta['config_abi'] == 1
    assert meta['commit'] == (root / 'etc/n1-build/source-commit').read_text().strip()
    assert "DISTRIB_RELEASE='%s'" % meta['version'] in (root / 'etc/openwrt_release').read_text()
    for name in payloads:
        actual = hashlib.file_digest(archive.extractfile(name), 'sha256').hexdigest()
        with (root / '.factory' / name).open('rb') as source:
            assert actual == hashlib.file_digest(source, 'sha256').hexdigest(), name
PYUPGRADE
python3 - "$root/.factory/rootfs.tar.gz" <<'PYFACTORY'
import sys,tarfile
with tarfile.open(sys.argv[1]) as archive:
    names=set(archive.getnames())
    assert {'etc/shadow','etc/rc.local.orig','usr/sbin/emmc','usr/bin/sing-box'} <= names
    assert archive.extractfile('etc/shadow').read().splitlines()[0].split(b':')[1] == b''
    assert not any(n.startswith(('root/.ssh','root/.ash_history','etc/dropbear/dropbear_','etc/ssh/ssh_host_')) for n in names)
    assert not any(m.uid != 0 or m.gid != 0 for m in archive)
PYFACTORY
# Btrfs firstboot recovery requires this initial read-only Btrfs snapshot.
btrfs subvolume list "$root" | grep -Eq 'path \.snapshots/etc-000$'
btrfs property get -ts "$root/.snapshots/etc-000" ro | grep -qx 'ro=true'
[[ -d "$root/lib/modules/$KERNEL_RELEASE" ]]
[[ -f "$temp/boot/config-$KERNEL_RELEASE" ]]
grep -q "DISTRIB_RELEASE='$FIRMWARE_VERSION'" "$root/etc/openwrt_release"
for file in "etc/init.d/$PROXY_SERVICE" www/cgi-bin/luci etc/uci-defaults/zz-spadesv-n1 usr/libexec/n1/proxy-preset.sh \
    etc/init.d/n1-hardware usr/sbin/n1-install usr/sbin/emmc usr/libexec/n1/upgrade usr/sbin/openwrt-install-amlogic; do
    [[ -x "$root/$file" && $(stat -c %u:%g "$root/$file") == 0:0 ]]
done
[[ $(cat "$root/etc/n1-build/upgrade-abi") == 1 ]]
modules=(nft_tproxy nft_socket nf_tproxy_ipv4 nf_socket_ipv4 tun
         nf_flow_table nf_flow_table_inet nft_flow_offload)
for module in "${modules[@]}"; do
    found=$(find "$root/lib/modules/$KERNEL_RELEASE/kernel" -type f -name "$module.ko" -print -quit)
    [[ -n "$found" ]]
done
# Do not ship generic ImageBuilder kernel modules beside the pinned Flippy tree.
mapfile -t module_releases < <(find "$root/lib/modules" -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
[[ ${#module_releases[@]} -eq 1 && ${module_releases[0]} == "$KERNEL_RELEASE" ]]
grep -Eq '^CONFIG_BTRFS_FS=[ym]$' "$temp/boot/config-$KERNEL_RELEASE"
if grep -q '^CONFIG_BTRFS_FS=m$' "$temp/boot/config-$KERNEL_RELEASE"; then
    found=$(find "$root/lib/modules/$KERNEL_RELEASE/kernel" -type f -name 'btrfs.ko' -print -quit)
    [[ -n "$found" ]]
fi
cmp "$project/files/common/etc/uci-defaults/zz-spadesv-n1" "$root/etc/uci-defaults/zz-spadesv-n1"
cmp "$project/files/common/etc/sysctl.d/99-n1-bypass.conf" "$root/etc/sysctl.d/99-n1-bypass.conf"
cmp "$project/files/$N1_SYSTEM/usr/libexec/n1/proxy-preset.sh" "$root/usr/libexec/n1/proxy-preset.sh"
python3 "$project/scripts/check-rootfs.py" "$root" "$temp/rootfs-audit.json"
cmp "$project/files/common/usr/libexec/platform/packet-steering.sh" "$root/usr/libexec/platform/packet-steering.sh"
[[ -x "$root/usr/libexec/platform/packet-steering.sh" ]]
[[ -x "$root/usr/bin/perl" && -x "$root/usr/sbin/balethirq.pl" ]]
[[ -f "$root/etc/balance_irq" ]]
for script in usr/sbin/openwrt-install-amlogic usr/sbin/openwrt-update-amlogic \
    usr/sbin/openwrt-backup sbin/firstboot; do
    [[ -x "$root/$script" ]]
    bash -n "$root/$script"
done
# No optional application provisioning may remain in the eMMC installer.
if grep -Eiq 'docker|adguard' "$root/usr/sbin/openwrt-install-amlogic" \
    "$root/usr/sbin/openwrt-update-amlogic" "$root/etc/first_run.sh"; then
    echo 'Unwanted application setup remains in eMMC installer' >&2
    exit 1
fi
# Execute version queries only under userspace emulation, never target disk tools.
qemu-aarch64 -L "$root" "$root/sbin/kmod" --version > "$project/dist/kmod-version.txt"
qemu-aarch64 -L "$root" "$root/usr/bin/sing-box" version > "$project/dist/sing-box-version.txt"
[[ -s "$temp/boot/dtb/amlogic/meson-gxl-s905d-phicomm-n1.dtb" ]]
[[ -s "$temp/boot/u-boot-n1.bin" ]]
[[ $(stat -c %s "$root/lib/u-boot/u-boot-2015-phicomm-n1.bin") == 4194304 ]]
grep -Fq 'meson-gxl-s905d-phicomm-n1.dtb' "$temp/boot/uEnv.txt"
backup_paths=(etc/homeproxy/certs/ etc/homeproxy/ruleset/
              etc/homeproxy/resources/direct_list.txt etc/homeproxy/resources/proxy_list.txt)

for path in "${backup_paths[@]}"; do
    grep -Fxq "./$path" "$root/etc/amlogic_backup_list.conf"
done
grep -Fxq '/usr/libexec/platform/packet-steering.sh >/dev/null 2>&1' "$root/etc/rc.local"
# Presentation and hardware defaults were finalized before the etc snapshot.
[[ ! -e "$root/etc/profile.d/30-sysinfo.sh" ]]
[[ ! -e "$root/usr/share/luci/menu.d/luci-app-amlogic.json" ]]
[[ -L "$root/etc/rc.d/S18n1-hardware" ]]
[[ -x "$root/usr/sbin/n1-install" && -x "$root/etc/init.d/n1-hardware" ]]
cmp "$project/files/common/etc/init.d/n1-hardware" "$root/etc/init.d/n1-hardware"
cmp "$root/etc/banner" "$root/.snapshots/etc-000/banner"
cmp "$root/etc/rc.local.orig" "$root/.snapshots/etc-000/rc.local.orig"
grep -Fxq '    echo 0 > /sys/class/leds/n1:white:status/brightness' "$root/etc/rc.local"
[[ $(wc -l < "$root/etc/model_database.txt") -eq 1 ]]
cp "$root/etc/n1-build/native-audit.json" "$project/dist/native-audit.json"
(cd "$root"; sha256sum usr/sbin/balethirq.pl etc/balance_irq \
    usr/libexec/platform/packet-steering.sh etc/rc.local) \
    > "$project/dist/network-steering-sha256sums.txt"
{
    echo 'Packaged N1 image: static audit passed'
    echo "$DISTRIBUTION: $FIRMWARE_VERSION"
    echo "Kernel: $KERNEL_RELEASE"
    echo "Flippy packit commit: $PACKIT_COMMIT"
    echo "Project commit: $(git -c safe.directory="$project" -C "$project" rev-parse HEAD)"
    echo 'Ownership: CGI, init script, preset uid/gid 0:0'
    echo 'N1 preset and sysctl: identical to project sources'
    echo 'Kernel module files: present for selected release'
    echo 'Module directory: only the pinned Flippy release'
    echo 'Btrfs: kernel support and target userspace tools present'
    echo 'Initial etc snapshot: .snapshots/etc-000 exists and is read-only'
    echo 'Network steering: one platform entry for netifd and rc.local'
    echo 'Runtime USB, network, DNS, proxy and reboot acceptance: PENDING'
} > "$project/dist/image-audit.txt"
chmod 0644 "$project/dist/image-audit.txt" "$project/dist/network-steering-sha256sums.txt"
