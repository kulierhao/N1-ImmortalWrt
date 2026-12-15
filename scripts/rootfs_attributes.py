#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Record ImageBuilder ownership and extended metadata before normalization."""
import json
import stat
import sys
import tarfile
from pathlib import Path


def audit(source, root, report):
    critical = {'etc/shadow', 'etc/rc.common', 'etc/init.d/umount',
                'usr/libexec/n1/upgrade', 'usr/libexec/n1/backup'}
    modes, special = {}, []
    with tarfile.open(source, 'r|gz') as archive:
        for member in archive:
            name = member.name.removeprefix('./')
            # Record attribute names only. Values may be binary or confidential.
            attributes = sorted(k for k in member.pax_headers
                                if 'xattr' in k or 'acl.' in k or 'selinux' in k)
            if member.uid or member.gid or attributes or member.mode & 0o6000:
                special.append(dict(path=name, uid=member.uid, gid=member.gid,
                                    mode=oct(member.mode), attributes=attributes))
            if name in critical:
                if name in modes or not member.isfile():
                    raise ValueError(f'Unexpected critical file: {name}')
                modes[name] = stat.S_IMODE(member.mode)
    report.write_text(json.dumps(dict(input_modes=modes, special_entries=special), indent=2) + '\n')
    if modes.keys() != critical:
        raise ValueError(f'Missing critical rootfs files: {critical - modes.keys()}')
    for name, mode in modes.items():
        actual = (root / name).lstat().st_mode
        if not stat.S_ISREG(actual) or stat.S_IMODE(actual) != mode:
            raise ValueError(f'Rootfs file mode changed during extraction: {name}')
    if special:
        print(f'ImageBuilder: {len(special)} entries with special attributes or ownership, see {report.name}')


if __name__ == '__main__':
    audit(*map(Path, sys.argv[1:]))
