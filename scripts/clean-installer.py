#!/usr/bin/env python3
"""Remove optional Docker/AdGuard setup from the pinned eMMC installer only."""
from pathlib import Path
import sys


def clean(source):
    start = '        cat >etc/docker/daemon.json <<EOF\n'
    end = '        echo "Edit configuration file ..."\n'
    assert source.count(start) == source.count(end) == 1, 'Unknown installer application block'
    a, b = source.index(start), source.index(end)
    assert a < b
    result = source[:a] + source[b:]
    for line in [
        '        ln -sf ../init.d/dockerd S99dockerd\n',
        'mkdir -p /mnt/${EMMC_NAME}p4/docker /mnt/${EMMC_NAME}p4/AdGuardHome/data\n',
    ]:
        assert result.count(line) == 1, 'Unknown installer optional setup'
        result = result.replace(line, '')
    assert 'docker' not in result.lower() and 'adguard' not in result.lower()
    # Declining mainline U-Boot must also mean preserve the existing vendor loader
    # unless the owner explicitly selects the bundled vendor image.
    anchor = '# backup old bootloader\n'
    assert result.count(anchor) == 1
    result = result.replace(anchor, '''# N1: preserve existing eMMC bootloader by default.
[[ "${N1_WRITE_VENDOR_BOOTLOADER:-0}" == 1 ]] || ANDROID_UBOOT=""

''' + anchor)
    old = '            (cd / && tar cf - $src) | tar xf -\n'
    assert result.count(old) == 1
    result = result.replace(old, '''            if [[ "${N1_INSTALL_MODE:-migrate}" == fresh && "$src" == etc ]]; then
                # Copy factory /etc, not the USB system's live password/config.
                (cd /.snapshots/etc-000 && tar cf - .) | tar xf - -C etc || error_msg "Factory etc copy failed"
            elif [[ "${N1_INSTALL_MODE:-migrate}" == fresh && "$src" == root ]]; then
                # Preserve the loader backup, not live SSH keys/history.
                cp -a /root/BackupOldBootloader.img root/ || error_msg "Bootloader backup copy failed"
            else
                (cd / && tar cf - "$src") | tar xf - || error_msg "System copy failed: $src"
            fi
''')
    # Do not mask a source tar failure behind a successful destination tar.
    assert result.startswith('#!/bin/bash\n')
    result = result.replace('#!/bin/bash\n', '#!/bin/bash\nset -o pipefail\n', 1)
    return result


if __name__ == '__main__':
    path = Path(sys.argv[1])
    path.write_text(clean(path.read_text()))
