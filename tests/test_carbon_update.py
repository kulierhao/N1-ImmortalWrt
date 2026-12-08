#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Regression guard: signed Carbon LuCI updater remains independent of firmware."""
import os
import runpy
import subprocess
import tempfile
from pathlib import Path

base = Path(__file__).resolve().parents[1]
check_carbon_updater = runpy.run_path(str(base / 'scripts/check_carbon_updater.py'))['check_carbon_updater']
builder = (base / 'scripts/build-rootfs.sh').read_text()
audit = (base / 'scripts/check-rootfs.py').read_text()
assert 'awk -v v="$CARBON_PACKAGE_VERSION"' not in builder
assert 'CARBON_APK_SHA256' in builder
assert 'CARBON_KEY_SHA256' in builder
assert '--keys-dir "$work/carbon-keys" verify' in builder
assert 'ib/files/etc/apk/keys/$CARBON_KEY' not in builder
assert "re.fullmatch(r'luci-theme-carbon><Q1" in audit
# Local APK installs naturally record a Q1 checksum constraint. It is not a
# version= pin; the author updater can replace it by adding a newer local APK.
import re
valid_carbon = re.compile(r'luci-theme-carbon><Q1[A-Za-z0-9+/]+={0,2}\Z')
assert valid_carbon.fullmatch('luci-theme-carbon><Q15K7qxkWxlMQOjeGtRK4sKcAvbWE=')
assert not valid_carbon.fullmatch('luci-theme-carbon=1.1.6-r1')
assert not valid_carbon.fullmatch('luci-theme-carbon><Q1not-valid!')
assert 'luci-theme-carbon' != 'luci-theme-carbon=1.1.6-r1'
assert "root / 'etc/apk/keys/carbon-apk.pem'" in audit

# The rootfs audit has to accept both signed offline install forms.
apk = 'apk --keys-dir "$key_dir" --repositories-file '
verify = apk + '/dev/null --no-network verify "$package"'
legacy = verify + '\n' + apk + '/dev/null --no-network add "$package"'
tagged = '\n'.join((verify, '_index="$key_dir/carbon-empty.adb"',
                    '''printf '@%s %s\\n' "$_tag" "$_index" >> "$_file"''',
                    'repos=$(apk_repos_file)', apk + '"$repos" --no-network add "$package"'))
with tempfile.TemporaryDirectory() as temp:
    keys = Path(temp)
    check_carbon_updater(legacy, keys)
    index = keys / 'carbon-empty.adb'
    index.write_bytes(b'fixture')
    check_carbon_updater(tagged, keys)
    for invalid in (tagged.replace('--no-network add', 'add'),
                    tagged.replace(' verify ', ' --allow-untrusted verify '),
                    tagged.replace('repos=$(apk_repos_file)', 'repos=/etc/apk/repositories'),
                    tagged.replace('"$_tag" "$_index"', '"$_tag" "$remote"')):
        try:
            check_carbon_updater(invalid, keys)
        except AssertionError:
            pass
        else:
            raise AssertionError('Accepted changed Carbon offline installation contract')
    index.unlink()
    try:
        check_carbon_updater(tagged, keys)
    except AssertionError:
        pass
    else:
        raise AssertionError('Accepted tagged installation without the bundled index')

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    live, image = root / 'live', root / 'image'
    for path in (live / 'usr/share/carbon/version', image / 'usr/share/carbon/version'):
        path.parent.mkdir(parents=True, exist_ok=True)
    tool = root / 'apk'
    tool.write_text('''#!/bin/sh
[ "$1" = version ] && [ "$2" = -t ] || exit 12
case "$3:$4" in
    1.1.7-r1:1.1.6-r1) echo '>' ;;
    1.1.6-r1:1.1.7-r1) echo '<' ;;
    1.1.6-r1:1.1.6-r1) echo '=' ;;
    *) exit 9 ;;
esac
''')
    tool.chmod(0o755)
    script = '''
set -Eeuo pipefail
die() { echo "$*" >&2; exit 1; }
source "$1"
n1_check_carbon_transition "$2" "$3"
'''
    def case(old, new):
        for version, value in (
            (live / 'usr/share/carbon/version', old),
            (image / 'usr/share/carbon/version', new),
        ):
            if value is None:
                version.unlink(missing_ok=True)
            else:
                version.write_text(value + '\n')
        return subprocess.run(['bash','-c',script,'sh',
                               str(base / 'files/common/usr/libexec/n1/packages.sh'),
                               str(live),str(image)],
                              env={**os.environ,'PATH':str(root)+':'+os.environ['PATH']},
                              capture_output=True,text=True)
    assert case('1.1.6-r1','1.1.7-r1').returncode == 0
    assert case('1.1.6-r1','1.1.6-r1').returncode == 0
    downgraded = case('1.1.7-r1','1.1.6-r1')
    assert downgraded.returncode != 0 and '降级' in downgraded.stderr
    assert case('garbage','1.1.6-r1').returncode != 0
    assert case('1.1.6-r1',None).returncode != 0
    assert case(None,'1.1.6-r1').returncode == 0

print('Carbon signed offline installs (legacy and tagged), version freedom and downgrade safety passed.')
