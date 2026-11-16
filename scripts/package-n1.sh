#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -Eeuo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$project/scripts/lib.sh"
upstream=${1:?Pass the pinned Ophub checkout directory}
upstream=$(realpath "$upstream")
[[ $(git -C "$upstream" rev-parse HEAD) == "$OPHUB_COMMIT" ]] || { echo 'Unexpected Ophub commit' >&2; exit 1; }
kernel="$project/.work/kernel-$KERNEL_VERSION.tar.gz"
mkdir -p "$project/.work" "$project/dist" "$upstream/openwrt-armsr" "$upstream/make-openwrt/kernel/$KERNEL_TAG"
if [[ ! -f "$kernel" ]]; then
    curl --fail --location --retry 3 --max-time 600 \
        "https://github.com/ophub/kernel/releases/download/kernel_$KERNEL_TAG/$KERNEL_VERSION.tar.gz" -o "$kernel"
fi
python3 "$project/scripts/check-kernel.py" "$kernel" "$project/dist/kernel-audit.json"
tar -xzf "$kernel" -C "$upstream/make-openwrt/kernel/$KERNEL_TAG"
cp "$project/dist/n1-$N1_SYSTEM-$FIRMWARE_VERSION-rootfs.tar.gz" "$upstream/openwrt-armsr/"
python3 "$project/scripts/prepare-ophub.py" "$upstream"
# Route Ophub startup through the same platform hook used by netifd.
python3 - "$upstream/make-openwrt/openwrt-files/common-files/etc/custom_service/start_service.sh" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
source = path.read_text()
old = '(perl /usr/sbin/balethirq.pl >/dev/null 2>&1) &'
new = '(/usr/libexec/platform/packet-steering.sh >/dev/null 2>&1) &'
if source.count(old) == 1:
    path.write_text(source.replace(old, new))
elif source.count(new) != 1:
    raise SystemExit('Unknown Ophub network startup entry; refusing to patch')
PY
(
    cd "$upstream"
    # Ophub's default N1 Btrfs image layout: BOOT 256 MiB, ROOTFS 1024 MiB.
    sudo bash ./remake -b s905d -r ophub/kernel -u "$KERNEL_TAG" \
        -k "$KERNEL_VERSION" -a false -p 192.168.2.2 -s 256/1024 -n spadesv
) 2>&1 | tee "$project/dist/packaging.log"
mkdir -p "$project/dist/release"
mapfile -t images < <(find "$upstream/openwrt/out" -maxdepth 1 -type f -name "*s905d*${KERNEL_VERSION}*.img.gz")
[[ ${#images[@]} -eq 1 ]] || { echo 'Expected exactly one pinned N1 image' >&2; exit 1; }
cp "${images[0]}" "$project/dist/release/"
sudo env N1_SYSTEM="$N1_SYSTEM" bash "$project/scripts/verify-image.sh" "$project/dist/release/$(basename "${images[0]}")"
(cd "$project/dist/release"; sha256sum -- *.img.gz > SHA256SUMS)
