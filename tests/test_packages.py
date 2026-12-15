#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Test package restoration in an isolated filesystem; never install host packages."""
import hashlib
import json
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
HELPER = PROJECT / 'files/common/usr/libexec/n1/packages.sh'


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


with tempfile.TemporaryDirectory() as temporary:
    base = Path(temporary)
    image = base / 'image'
    live = base / 'live'
    work = base / 'stage'
    work.mkdir()
    for name, content in {
        'etc/apk/world': 'base\n',
        'etc/apk/repositories.d/distfeeds.list': 'https://new.example/releases/25.12\n',
        'etc/apk/keys/official.pem': 'official key',
        'usr/bin/core': 'core binary',
        'lib/modules/kernel/core.ko': 'matching module',
    }.items():
        write(image / name, content)
    for name in ['root', 'bin', 'sbin', 'opt', 'www']:
        (image / name).mkdir()
    factory = image / '.factory'
    factory.mkdir()
    def rebuild_factory():
        with tarfile.open(factory / 'rootfs.tar.gz', 'w:gz') as archive:
            for name in ['root', 'etc', 'bin', 'sbin', 'lib', 'opt', 'usr', 'www']:
                archive.add(image / name, arcname=name)

    rebuild_factory()
    digest = hashlib.sha256(b'core binary').hexdigest()
    write(factory / 'system-files.sha256', digest + '  usr/bin/core\n')
    write(live / 'etc/apk/world', 'base\nextra-app\nextra-tls=2\n')
    write(live / 'etc/apk/repositories.d/customfeeds.list', 'https://custom.example/packages\n')
    write(live / 'etc/apk/repositories.d/distfeeds.list', 'https://old.example/releases/old\n')
    write(live / 'etc/apk/keys/official.pem', 'official key')
    write(live / 'etc/apk/keys/custom.pem', 'custom key')
    binary = base / 'bin'
    binary.mkdir()
    apk = binary / 'apk'
    write(apk, '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
root = Path(args[args.index('--root') + 1])
assert root.name == 'prepared-root', args
assert not any(v in args for v in ['--force-no-chroot', '--allow-untrusted', '--force-overwrite', '--force-broken-world'])
with open(os.environ['TEST_CALLS'], 'a') as stream:
    stream.write(json.dumps(args) + '\\n')
mode = os.environ.get('TEST_MODE', '')
if 'update' in args:
    sys.exit(1 if mode == 'unavailable' else 0)
if 'add' in args:
    assert os.environ.get('IPKG_INSTROOT') == '/'
    assert '--preserve-env' in args
    if mode == 'install-failure': sys.exit(2)
    assert 'base=1' in (root / 'etc/apk/world').read_text()
    (root / 'usr/bin/extra-app').write_text('restored app')
    (root / 'etc/config').mkdir(exist_ok=True)
    (root / 'etc/config/extra-app').write_text('new package defaults')
    if mode == 'replace-core': (root / 'usr/bin/core').write_text('bad replacement')
    sys.exit(0)
assert 'query' in args
if '--recursive' in args:
    result = [{'name':'base'}, {'name':'kernel'}, {'name':'kmod-base'}, {'name':'extra-app'}]
    if mode == 'new-kmod': result.append({'name':'kmod-extra'})
elif 'status' in args:
    result = [{'status':['installed', 'broken-scripts'] if mode == 'broken' else ['installed']}]
else:
    result = [{'name':'base','version':'1'}, {'name':'kernel','version':'6.12.103'}, {'name':'kmod-base','version':'1'}]
print(json.dumps(result))
''')
    apk.chmod(0o755)
    parser = binary / 'jsonfilter'
    write(parser, '''#!/usr/bin/env python3
import json, os, sys
args=sys.argv
path=args[args.index('-i')+1]
values=json.load(open(path))
mode=os.environ.get('TEST_MODE','')
if mode=='empty-plan' and path.endswith('/package-plan.json'): sys.exit(0)
if mode=='partial-plan' and path.endswith('/package-plan.json'):
    print('base')
    sys.exit(2)
if mode=='bad-status' and path.endswith('/package-status.json'):
    print('installed')
    sys.exit(2)
field=args[args.index('-e')+1].split('.')[1].replace('[*]','')
for value in values:
    item=value[field]
    if isinstance(item,list):
        for entry in item: print(entry)
    else: print(item)
''')
    parser.chmod(0o755)
    attributes = binary / 'getfattr'
    write(attributes, '#!/bin/sh\nexit 0\n')
    attributes.chmod(0o755)
    calls = base / 'calls'
    env = {**os.environ, 'PATH': str(binary) + ':' + os.environ['PATH'], 'TEST_CALLS': str(calls)}
    script = '''set -Eeuo pipefail
die() { echo "$*" >&2; exit 1; }
. "$1"
n1_prepare_packages "$2" "$3" "$4"
printf '%s\\n' "$package_count" "$prepared_root"
'''

    def run(mode=''):
        calls.unlink(missing_ok=True)
        return subprocess.run(['bash', '-c', script, 'test', str(HELPER), str(live), str(image), str(work)],
                              capture_output=True, text=True, env={**env, 'TEST_MODE': mode})

    result = run()
    assert result.returncode == 0, result.stderr
    prepared = work / 'prepared-root'
    assert (prepared / 'usr/bin/extra-app').read_text() == 'restored app'
    assert (prepared / 'etc/apk/world').read_text() == 'base\nextra-app\nextra-tls=2\n'
    assert (prepared / 'etc/apk/repositories.d/distfeeds.list').read_text().startswith('https://new.example')
    assert (prepared / 'etc/apk/repositories.d/customfeeds.list').read_text().startswith('https://custom.example')
    assert (prepared / 'etc/apk/keys/custom.pem').exists()
    # A same-name target-release feed must never be silently replaced.
    conflicting_feed = image / 'etc/apk/repositories.d/customfeeds.list'
    write(conflicting_feed, 'https://new.example/feeds\n')
    rebuild_factory()
    assert run().returncode != 0
    assert not calls.exists(), 'Feed conflict must abort before invoking APK'
    write(conflicting_feed, 'https://custom.example/packages\n')
    rebuild_factory()
    assert run().returncode == 0
    conflicting_feed.unlink()
    rebuild_factory()
    for mode in ['unavailable', 'new-kmod', 'install-failure', 'broken', 'replace-core',
                 'empty-plan','partial-plan','bad-status']:
        result = run(mode)
        assert result.returncode != 0, mode
        if mode in ('new-kmod','empty-plan','partial-plan'):
            assert not any('add' in json.loads(line) for line in calls.read_text().splitlines())
    write(live / 'etc/apk/world', 'base\n')
    result = run()
    assert result.returncode == 0, result.stderr
    assert not calls.exists(), 'No additional packages should not contact repositories'
    write(live / 'etc/apk/world', 'base\nextra-app\n')
    write(live / 'etc/apk/keys/official.pem', 'different key')
    assert run().returncode != 0
    assert not calls.exists(), 'A conflicting key must not replace target trust'
    write(live / 'etc/n1-build/apk-keys.sha256',
          hashlib.sha256(b'different key').hexdigest() + '  etc/apk/keys/official.pem\n')
    result = run()
    assert result.returncode == 0, result.stderr
    assert (prepared / 'etc/apk/keys/official.pem').read_text() == 'official key'

    # Migrating from the older N1 image must not resurrect its bundled Argon.
    write(image / 'etc/apk/world', 'base\nluci-theme-carbon=1.1.6-r1\n')
    rebuild_factory()
    write(live / 'etc/n1-build/build.env', 'ARGON_VERSION=3.1.4\n')
    write(live / 'etc/apk/world',
          'base\nluci-theme-argon=3.1.4-r1\n'
          'luci-i18n-argon-config-zh-cn=3.1.4-r1\nextra-app\n')
    result = run()
    assert result.returncode == 0, result.stderr
    assert (work / 'packages.list').read_text() == 'extra-app\n'
    assert not any('argon' in line for line in calls.read_text().splitlines())
    (live / 'etc/n1-build/build.env').unlink()
    write(live / 'etc/apk/world', 'base\nextra-app\n')
    write(image / 'etc/apk/world', 'base\n')
    rebuild_factory()

    for name in ['enabled', 'disabled', 'umount', 'dual']:
        file = live / 'etc/init.d' / name
        write(file, '#!/bin/sh\n'); file.chmod(0o755)
        target = prepared / 'etc/init.d' / name
        write(target, '#!/bin/sh\n'); target.chmod(0o755)
    (live / 'etc/rc.d').mkdir()
    (live / 'etc/rc.d/S50enabled').symlink_to('../init.d/enabled')
    (live / 'etc/rc.d/K90umount').symlink_to('../init.d/umount')
    for link in ['S20dual', 'K80dual']:
        (live / 'etc/rc.d' / link).symlink_to('../init.d/dual')
    (prepared / 'etc/rc.d').mkdir()
    (prepared / 'etc/rc.d/S30umount').symlink_to('../init.d/umount')
    chroot = binary / 'chroot'
    write(chroot, '#!/bin/sh\n[ "$IPKG_INSTROOT" = / ] && [ "$N1_SERVICE_STATE" = 2 ] || exit 1\nprintf "%s %s\\n" "$4" "$5" >> "$SERVICE_CALLS"\n')
    chroot.chmod(0o755)
    service_log = base / 'services'
    result = subprocess.run(['bash', '-c', '''set -Eeuo pipefail
die() { exit 1; }
. "$1"
n1_save_services "$2" "$4/services.list"
n1_restore_services "$3" "$4/services.list"
''', 'test', str(HELPER), str(live), str(prepared), str(work)],
                            capture_output=True, text=True, env={**env, 'SERVICE_CALLS': str(service_log)})
    assert result.returncode == 0, result.stderr
    assert '/etc/init.d/enabled enable' in service_log.read_text()
    assert '/etc/init.d/disabled disable' in service_log.read_text()
    assert (work / 'services.list').read_text().splitlines().count('umount stop-only') == 1
    assert '/etc/init.d/umount enable' in service_log.read_text()
    assert '/etc/init.d/dual enable' in service_log.read_text()
    assert not (prepared / 'etc/rc.d/S30umount').is_symlink()
print('Additional package restoration, dependency failure, kernel guards, trust and service state passed.')
