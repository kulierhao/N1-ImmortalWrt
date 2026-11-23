#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Reject unsafe uploaded N1 backup archives without touching the host root."""
import io
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path

project = Path(__file__).resolve().parents[1]
script = (project / "files/common/usr/libexec/n1/backup").read_text()

with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    upload = base / "n1-config.tar.gz"
    helper = base / "backup"
    source = script.replace("incoming=/tmp/n1-config.tar.gz", f"incoming={upload}")
    source = source.replace('[ "$(id -u)" -eq 0 ]', '[ 0 -eq 0 ]')
    helper.write_text(source)
    helper.chmod(0o755)

    def archive(name, kind=tarfile.REGTYPE, link=""):
        with tarfile.open(upload, "w:gz") as out:
            entry = tarfile.TarInfo(name)
            entry.type = kind
            entry.linkname = link
            data = b"setting"
            if kind == tarfile.REGTYPE:
                entry.size = len(data)
                out.addfile(entry, io.BytesIO(data))
            else:
                out.addfile(entry)

    def check(success):
        result = subprocess.run([str(helper), "check"], capture_output=True, text=True)
        assert (result.returncode == 0) == success, result.stderr

    archive("./etc/config/network")
    check(True)
    archive("../escape")
    check(False)
    archive("/etc/config/network")
    check(False)
    archive("./etc/config/escape", tarfile.SYMTYPE, "../../../../outside")
    check(False)
    archive("./etc/config/escape", tarfile.LNKTYPE, "../../../../outside")
    check(False)
    for kind in (tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE):
        archive('etc/config/special', kind)
        check(False)
    # The wrapper must return backend errors without scheduling a reboot.
    backend = base / 'vendor-backup'
    backend.write_text('#!/bin/sh\n[ "$N1_BACKUP_NO_REBOOT" = 1 ] || exit 9\nexit 7\n')
    backend.chmod(0o755)
    helper.write_text(source.replace('/usr/sbin/openwrt-backup', str(backend))
                      .replace('/tmp/upload', str(base / 'upload')))
    archive('etc/config/network')
    result = subprocess.run([str(helper), 'restore'], capture_output=True, text=True)
    assert result.returncode == 7, result.stderr
    backend.write_text('#!/bin/sh\n[ "$N1_BACKUP_NO_REBOOT" = 1 ] || exit 9\necho "Backup restored"\n')
    uci = base / 'uci'
    uci.write_text('''#!/bin/sh
case "$*" in
    "-q get network.lan.proto") printf '%s\\n' "$LAN_PROTO" ;;
    "-q get network.lan.ipaddr") echo '192.168.4.25/24 10.1.2.3' ;;
    *) exit 1 ;;
esac
''')
    uci.chmod(0o755)
    helper.write_text(helper.read_text().replace('(sleep 3; reboot)', '(true)'))
    for proto, addresses in [('static', '192.168.4.25/24 10.1.2.3'), ('dhcp', '')]:
        result = subprocess.run([str(helper), 'restore'], capture_output=True, text=True,
                                env={**os.environ, 'PATH': f'{base}:{os.environ["PATH"]}', 'LAN_PROTO': proto})
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == addresses and 'Backup restored' in result.stderr
print("N1 backup preflight: safe archive, traversal, absolute paths and links passed.")
