#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 SpadesV
# Hash adaptation: Copyright 2009-2010 Jo-Philipp Wich; algorithm by Paul Hsieh.
"""Add the native build row, LuCI resource version, and translation catalog."""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

# SuperFastHash and LMO layout follow OpenWrt LuCI's po2lmo.c/lib/lmo.c.
# Hash algorithm by Paul Hsieh; LuCI implementation by Jo-Philipp Wich,
# Apache-2.0. https://github.com/openwrt/luci/tree/master/modules/luci-base/src
# Keep the usual LuCI _('...') API; do not branch on browser language in the view.
def sfh(data):
    mask = 0xffffffff
    def u(x): return x & mask
    def word(i): return data[i] | data[i+1] << 8
    h = len(data)
    end = len(data) // 4 * 4
    for i in range(0, end, 4):
        h = u(h + word(i))
        tmp = u(word(i+2) << 11) ^ h
        h = u(h << 16) ^ tmp
        h = u(h + (h >> 11))
    rem = len(data) % 4
    if rem == 3:
        h = u(h + word(end)); h = u(h ^ u(h << 16))
        c = data[end+2] if data[end+2] < 128 else data[end+2] - 256
        h = u(h ^ u(c << 18)); h = u(h + (h >> 11))
    elif rem == 2:
        h = u(h + word(end)); h = u(h ^ u(h << 11)); h = u(h + (h >> 17))
    elif rem == 1:
        c = data[end] if data[end] < 128 else data[end] - 256
        h = u(h + c); h = u(h ^ u(h << 10)); h = u(h + (h >> 1))
    h = u(h ^ u(h << 3)); h = u(h + (h >> 5))
    h = u(h ^ u(h << 4)); h = u(h + (h >> 17))
    h = u(h ^ u(h << 25)); h = u(h + (h >> 6))
    return h


def catalog(messages):
    blob = bytearray(); entries = []
    for key, value in messages.items():
        value = value.encode()
        entries.append((sfh(key.encode()), 1, len(blob), len(value)))
        blob.extend(value); blob.extend(b'\0' * (-len(value) % 4))
    offset = len(blob)
    for entry in sorted(entries): blob.extend(struct.pack('>IIII', *entry))
    blob.extend(struct.pack('>I', offset))
    return blob


def build_revision(source, run_number='', run_attempt=''):
    short_hash = source[:7] if re.fullmatch(r'[0-9a-f]{40}', source) else ''
    if run_number:
        if not (re.fullmatch(r'[1-9][0-9]*', run_number) and
                re.fullmatch(r'[1-9][0-9]*', run_attempt) and short_hash):
            raise ValueError('Invalid Actions build identity')
        revision = 'R' + run_number
        if run_attempt != '1':
            revision += '.' + run_attempt
        return revision + ' · ' + short_hash
    return short_hash or 'local'


def version_luci_header(source, revision):
    # The common header also sets the query string used by L.require() for
    # every view and module. APK versions can match across firmware builds.
    tag = r'(<script src="\{\{\s*resource\s*\}\}/luci\.js\?v=[^"\n]+)(">)'
    suffix = '-n1-' + revision.replace(' · ', '-')
    source, count = re.subn(tag, lambda m: m[1] + suffix + m[2], source)
    if count != 1:
        raise ValueError('Unknown LuCI resource loader in header.ut')
    return source


def customize(root):
    metadata = root / 'etc/n1-build'
    revision = build_revision((metadata / 'source-commit').read_text().strip(),
                              os.environ.get('GITHUB_RUN_NUMBER', ''),
                              os.environ.get('GITHUB_RUN_ATTEMPT', ''))
    path = root / 'www/luci-static/resources/view/status/include/10_system.js'
    original = path.read_bytes()
    text = original.decode()
    # Insert at the field boundary; preserve native table and sensor rendering.
    pattern = r"_\(['\"]Local Time['\"]\)\s*,"
    assert len(re.findall(pattern, text)) == 1, 'Unknown status view layout'
    maintainer = "_('Firmware Maintainer'), E('span', {}, [E('a', { href: 'https://github.com/spadesv/N1-ImmortalWrt', target: '_blank', rel: 'noopener noreferrer' }, 'SpadesV'), " + json.dumps(' (' + revision + ')', ensure_ascii=False) + "]), "
    text = re.sub(pattern, lambda m: maintainer + m.group(0), text)
    path.write_text(text)
    (metadata / 'build-revision').write_text(revision + '\n')
    header = root / 'usr/share/ucode/luci/template/header.ut'
    header.write_text(version_luci_header(header.read_text(), revision))
    directory = root / 'usr/lib/lua/luci/i18n'
    directory.mkdir(parents=True, exist_ok=True)
    project = Path(__file__).resolve().parents[1]
    for file in (project / 'config/i18n').glob('*.json'):
        (directory / f'n1.{file.stem}.lmo').write_bytes(catalog(json.loads(file.read_text())))
    (root / 'etc/n1-build/status-upstream-sha256').write_text(hashlib.sha256(original).hexdigest() + '\n')


if __name__ == '__main__': customize(Path(sys.argv[1]))
