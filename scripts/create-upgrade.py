#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Create the N1 upgrade container from the frozen factory payloads."""
import hashlib
import json
import sys
import tarfile
import tempfile
from pathlib import Path


def create(factory, destination, version, commit):
    factory, destination = Path(factory), Path(destination)
    names = ['rootfs.tar.gz', 'boot.tar.gz', 'boot-mode',
             'system-files.sha256', 'boot-files.sha256']
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        metadata = {'format': 1, 'project': 'spadesv/N1-ImmortalWrt',
                    'board': 'phicomm,n1', 'config_abi': 1,
                    'version': version, 'commit': commit}
        (work / 'metadata.json').write_text(json.dumps(metadata) + '\n')
        sums = []
        for name in names:
            source = factory / name
            sums.append(hashlib.sha256(source.read_bytes()).hexdigest() + '  ' + name)
        sums.append(hashlib.sha256((work / 'metadata.json').read_bytes()).hexdigest() + '  metadata.json')
        (work / 'SHA256SUMS').write_text('\n'.join(sums) + '\n')
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(destination, 'w', format=tarfile.USTAR_FORMAT) as archive:
            for name in names + ['metadata.json', 'SHA256SUMS']:
                source = factory / name if name in names else work / name
                info = archive.gettarinfo(str(source), arcname=name)
                info.uid = info.gid = 0
                info.uname = info.gname = ''
                info.mode = 0o600
                with source.open('rb') as stream:
                    archive.addfile(info, stream)


if __name__ == '__main__':
    if len(sys.argv) == 3:
        import re
        root = Path(sys.argv[1]).parent
        version = re.search(r"^DISTRIB_RELEASE='([0-9.]+)'$",
                            (root / 'etc/openwrt_release').read_text(), re.M).group(1)
        create(sys.argv[1], sys.argv[2], version,
               (root / 'etc/n1-build/source-commit').read_text().strip())
    else:
        create(*sys.argv[1:])
