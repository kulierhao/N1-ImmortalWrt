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
    return result


if __name__ == '__main__':
    path = Path(sys.argv[1])
    path.write_text(clean(path.read_text()))
