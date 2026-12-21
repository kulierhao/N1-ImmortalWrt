#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Generate the archive in its final location. The feed path inside the
# archive is used after extraction by n1_prepare_packages.
set -Eeuo pipefail
cd "${1:?fixture directory required}"
[[ -s repo/packages.adb && -s test.pem && ! -e image ]]
mkdir -p image/{root,etc/apk/{keys,repositories.d},bin,sbin,lib,opt,usr,www,.factory}
cp test.pem image/etc/apk/keys/
printf '%s\n' "$PWD/repo/packages.adb" > image/etc/apk/repositories.d/distfeeds.list
mode=()
if (( EUID != 0 )); then mode+=(--usermode); fi
"${2:-apk}" --root "$PWD/image" --arch aarch64_generic add --initdb "${mode[@]}" base
cd image
sha256sum usr/bin/core > .factory/system-files.sha256
tar -czpf .factory/rootfs.tar.gz root etc bin sbin lib opt usr www
tar -xOzf .factory/rootfs.tar.gz etc/apk/repositories.d/distfeeds.list | cmp - etc/apk/repositories.d/distfeeds.list
