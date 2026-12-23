#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in a private mount and PID namespace on the ARM64 Actions runner.
set -Eeuo pipefail
[[ $EUID == 0 && $$ == 1 && $(uname -m) == aarch64 ]]
export LC_ALL=C
shopt -s nullglob
images=(dist/release/*.img.gz)
[[ ${#images[@]} == 1 && -s dist/migration.tar ]]
(cd dist/release && sha256sum -c SHA256SUMS)
work=$(mktemp -d)
loops=()
cleanup() {
    cd /
    if findmnt -rn -o TARGET | grep "^$work/" >/dev/null; then
        while read -r path; do
            umount "$path" || return 1
        done < <(findmnt -rn -o TARGET | grep "^$work/" | sort -r)
    fi
    for device in "${loops[@]}"; do losetup -d "$device" || return 1; done
    rm -rf -- "$work"
}
trap cleanup EXIT
gzip -dc "${images[0]}" > "$work/disk"
source_disk=$(losetup -rPf --show "$work/disk")
loops+=("$source_disk")
live=$work/live
mkdir "$live" "$work/image" "$work/result"
mount -t btrfs -o ro,rescue=nologreplay,subvolid=5 "${source_disk}p2" "$work/image"
[[ $(cat "$work/image/etc/n1-build/source-commit") == "$1" ]]
cmp dist/build-revision.txt "$work/image/etc/n1-build/build-revision"
(cd "$work/image/.factory"; sha256sum -c SHA256SUMS)
# Test defaults in a separate copy, with no live host devices or kernel mounts.
preset=$work/preset
mkdir -p "$preset"/{tmp,dev,fixture}
ln -s tmp "$preset/var"
ln -s lib "$preset/lib64"
tar -xzpf "$work/image/.factory/rootfs.tar.gz" -C "$preset"
mknod -m 666 "$preset/dev/null" c 1 3
mknod -m 666 "$preset/dev/urandom" c 1 9
cp tests/check_firstboot.sh "$preset/fixture/firstboot-test"
cp tests/check_restore_arm64.sh "$preset/fixture/restore-test"
env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C chroot "$preset" /bin/sh /fixture/firstboot-test

tar -xzpf "$work/image/.factory/rootfs.tar.gz" -C "$live"
mkdir -p "$live"/{boot,tmp/lock,dev,sys,proc,run,mnt,image,stage,fixture}
chmod 1777 "$live/tmp"
ln -s tmp "$live/var"
ln -s lib "$live/lib64"
mount --bind "$work/image" "$live/image"
mount --bind /sys "$live/sys"
mount -o remount,bind,ro "$live/sys"
mount -t proc proc "$live/proc"
ln -s /proc/self/fd "$live/dev/fd"
for dev in null zero random urandom; do
    touch "$live/dev/$dev"
    mount --bind "/dev/$dev" "$live/dev/$dev"
done
tar -xf dist/migration.tar -C "$live/fixture"
cp tests/prepare_migration.sh "$live/fixture/"
# Expose only the disposable loop devices. No host disks or boot partition.
for slot in boot a b shared; do
    size=2G
    [[ $slot != boot ]] || size=512M
    [[ $slot != shared ]] || size=4G
    truncate -s "$size" "$work/$slot"
    device=$(losetup -f --show "$work/$slot")
    loops+=("$device")
    touch "$live$device"
    mount --bind "$device" "$live$device"
done
boot=${loops[1]}
a=${loops[2]}
b=${loops[3]}
# BusyBox df resolves paths against the mounts visible inside the chroot.
# Use a disposable shared filesystem for both package and upgrade staging.
shared=${loops[4]}
mkfs.btrfs -q -m single "$shared"
mount -t btrfs "$shared" "$live/stage"
mkfs.vfat -F32 -n EMMC_BOOT "$boot"
mount -t vfat "$boot" "$live/boot"
mkfs.btrfs -q -m single "$a"
tar --no-same-owner --no-same-permissions -xzf "$work/image/.factory/boot.tar.gz" -C "$live/boot" ./zImage ./uInitrd ./uEnv.txt
sed -i -E "s/root=UUID=[^[:space:]]+/root=UUID=$(blkid -s UUID -o value "$a")/" "$live/boot/uEnv.txt"
# Use the packaged functions, without the CLI entry point or device reboot.
sed -e '/^main "\$@"/d' -e 's|/sbin/reboot|:|g' "$live/usr/libexec/n1/upgrade" > "$live/test-upgrade"
run_inside() {
    env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C chroot "$live" /bin/bash -seu -- "$@"
}
run_inside "$a" "$b" <<'ARM'
source /test-upgrade
trap 'echo "ARM64 test failed: $BASH_COMMAND (line $LINENO)" >&2' ERR
source /usr/libexec/n1/packages.sh
echo 'Checking signed package migration on ARM64'
cd /fixture
bash /fixture/prepare_migration.sh /fixture
mkdir -p live/etc/apk /stage/work
df -Pk /stage/work /stage /boot
printf 'base\nextra-app\n' > live/etc/apk/world
n1_prepare_packages /fixture/live /fixture/image /stage/work
[[ $(cat "$prepared_root/usr/bin/extra-app") == app ]]
[[ $(cat "$prepared_root/usr/lib/extra-dep/data") == dependency ]]
grep -Fx extra-app "$prepared_root/etc/apk/world"
apk --root "$prepared_root" --no-network info -e extra-app
apk --root "$prepared_root" --no-network info -e extra-dep
cd /
echo 'Checking upgrade with HomeProxy settings'
stage=/stage
upload=/stage/firmware.img.gz
root=$1
target=$2
active=2
inactive=3
mkdir -p /etc/homeproxy/rules
echo keep > /etc/homeproxy/rules/n1-test
chmod 600 /etc/homeproxy/rules/n1-test
# The runner already mounted the candidate read-only.
reuse_image() {
    image_root=/image
    payload=/image/.factory
    validate_payload
}
install keep fixture
[[ $(cat /stage/state) == done ]]
ARM
check_slot() {
    mount -t btrfs -o ro "$1" "$work/result"
    local uuid
    uuid=$(blkid -s UUID -o value "$1")
    grep -F "root=UUID=$uuid" "$live/boot/uEnv.txt"
    grep -Fx "UUID=$uuid / btrfs compress=zstd:1 0 1" "$work/result/etc/fstab"
    cmp "$work/result/etc/n1-build/factory.sha256" "$work/image/.factory/SHA256SUMS"
    [[ $(btrfs property get -ts "$work/result/.snapshots/etc-001" ro) == ro=true ]]
    [[ ! -e "$live/stage/boot-backup/pending" ]]
}
check_slot "$b"
sample=etc/homeproxy/rules/n1-test
[[ $(cat "$work/result/$sample") == keep && $(stat -c %a "$work/result/$sample") == 600 ]]
cp "$work/result/etc/n1-build/factory.sha256" "$live/etc/n1-build/"
umount "$work/result"
# install runs without the device worker's EXIT trap. Both staging
# directories must have been emptied by the two successful moves.
rmdir "$live/stage/next/boot-backup" "$live/stage/next/factory" "$live/stage/next"
run_inside "$b" "$a" <<'ARM'
source /test-upgrade
trap 'echo "ARM64 test failed: $BASH_COMMAND (line $LINENO)" >&2' ERR
echo 'Checking factory reset from the retained archive'
stage=/stage
upload=/stage/firmware.img.gz
root=$1
target=$2
active=3
inactive=2
install clean reset
[[ $(cat /stage/state) == done ]]
ARM
check_slot "$a"
[[ ! -e "$work/result/$sample" && -f "$work/result/etc/uci-defaults/zz-spadesv-n1" ]]
[[ "$live/stage/factory-2/rootfs.tar.gz" -ef "$live/stage/factory-3/rootfs.tar.gz" ]]
echo 'ARM64 package migration, Btrfs upgrade, FAT32 boot switch and reset passed.'
