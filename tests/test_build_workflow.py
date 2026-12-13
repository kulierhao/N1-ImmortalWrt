#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Exercise the workflow's release shell and privileged build handoff offline."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

project = Path(__file__).resolve().parents[1]
workflow = yaml.load((project / '.github/workflows/build.yml').read_text(), Loader=yaml.BaseLoader)
release_script = next(step['run'] for step in workflow['jobs']['release']['steps']
                      if step['name'] == '发布正式固件')
tag = 'immortalwrt-25.12.2-20261117'
commit = 'a' * 40
artifact = 'n1-firmware-123-1'
marker = '<!-- n1-build: ' + artifact + ' -->'

mock_gh = '''#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
base = Path(os.environ['RELEASE_FIXTURE'])
config = json.loads((base / 'scenario.json').read_text())
with (base / 'calls.jsonl').open('a') as calls:
    calls.write(json.dumps(args) + '\\n')
if args[0] == 'api':
    if config.get('api_error'):
        print('HTTP ' + str(config['api_error']), file=sys.stderr)
        sys.exit(1)
    path = args[1]
    if '/releases/tags/' in path:
        value = config.get('releases', {}).get(path.split('/releases/tags/')[1])
        if value is not None:
            print(json.dumps(value))
            sys.exit(0)
    elif '/git/ref/tags/' in path and path.split('/git/ref/tags/')[1] in config.get('tags', []):
        print('{}')
        sys.exit(0)
    print('HTTP 404', file=sys.stderr)
    sys.exit(1)
if args[:2] == ['release', config.get('fail_operation')]:
    sys.exit(1)
if args[:2] == ['release', 'download']:
    target = Path(args[args.index('--dir') + 1])
    shutil.copytree(base / 'firmware/release', target)
    if config.get('corrupt_download'):
        next(target.glob('*.img.gz')).write_text('corrupt')
elif args[0] != 'release' or args[1] not in ('create', 'edit', 'upload'):
    sys.exit(99)
'''


def release(draft, body=marker, source=commit):
    return {'draft': draft, 'body': body, 'target_commitish': source}


def run_case(config, selected, state='create', build_attempt=1, run_attempt=1):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        files = base / 'firmware/release'
        files.mkdir(parents=True)
        revision = 'R11' if build_attempt == 1 else f'R11.{build_attempt}'
        image = files / f'immortalwrt-25.12.2-n1-6.18.66-flippy-95+-{revision}.img.gz'
        if config.get('wrong_revision'):
            image = files / image.name.replace('R11', 'R10')
        image.write_bytes(b'checked firmware fixture')
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        (files / 'SHA256SUMS').write_text(f'{digest}  {image.name}\n')
        (base / 'firmware/build.env').write_text(
            'FIRMWARE_VERSION=25.12.2\nKERNEL_RELEASE=6.18.66-flippy-95+\n'
            'CARBON_PACKAGE_VERSION=1.1.6-r1\nN1_DEFAULT_LAN_IP=192.168.5.253\n')
        (base / 'firmware/resolved-package-versions.txt').write_text(
            'luci-app-homeproxy=1.0\nsing-box=1.0\n')
        (base / 'scenario.json').write_text(json.dumps(config))
        tools = base / 'bin'
        tools.mkdir()
        gh = tools / 'gh'
        gh.write_text(mock_gh)
        gh.chmod(0o755)
        env = {**os.environ, 'PATH': str(tools) + ':' + os.environ['PATH'],
               'RELEASE_FIXTURE': str(base), 'GH_REPO': 'spadesv/N1-ImmortalWrt',
               'GITHUB_SHA': commit, 'GITHUB_RUN_ID': '123', 'GITHUB_RUN_NUMBER': '11',
               'GITHUB_RUN_ATTEMPT': str(run_attempt),
               'FIRMWARE_ARTIFACT': f'n1-firmware-123-{build_attempt}', 'RELEASE_TAG': tag}
        result = subprocess.run(['bash', '-euo', 'pipefail', '-c', release_script],
                                cwd=base, env=env, capture_output=True, text=True)
        if config.get('wrong_revision'):
            assert result.returncode != 0 and '固件文件名与构建编号不匹配' in result.stderr
            assert not (base / 'calls.jsonl').exists()
            return
        calls = [json.loads(line) for line in (base / 'calls.jsonl').read_text().splitlines()]
        mutations = [call for call in calls if call[0] == 'release' and call[1] != 'download']
        if selected is None:
            assert result.returncode != 0, config
            assert not any('--draft=false' in call for call in mutations), calls
            return
        assert result.returncode == 0, result.stderr
        assert all(call[2] == selected for call in calls if call[0] == 'release'), calls
        operations = [call[1] for call in mutations]
        if state == 'published':
            assert not mutations, calls
        else:
            assert ('create' in operations) == (state == 'create'), calls
            assert operations[-2:] == ['upload', 'edit'], calls
            titles = [call[call.index('--title') + 1] for call in mutations if '--title' in call]
            assert titles == [f'N1 · ImmortalWrt 25.12.2 · {revision}'], calls
            assert str(image.relative_to(base)) in mutations[-2], calls
        assert any(call[:2] == ['release', 'download'] for call in calls)
        notes = (base / 'release-notes.md').read_text()
        assert '6.18.66-flippy-95+' in notes
        assert f'<!-- n1-build: n1-firmware-123-{build_attempt} -->' in notes
        for package in ('kmod-nft-queue', 'kmod-nft-socket', 'kmod-dummy'):
            assert f'`{package}`' not in notes, package
        assert '默认地址：`192.168.5.253`' in notes


run_case({}, tag)
other = release(False, body='previous firmware', source='b' * 40)
run_case({'releases': {tag: other}}, tag + '-r11')
run_case({'releases': {tag: release(True, body='unrelated draft')}}, tag + '-r11')
run_case({'tags': [tag]}, tag + '-r11')
run_case({'releases': {tag: release(True)}}, tag, state='resume')
run_case({'releases': {tag: release(False)}}, tag, state='published')
run_case({'releases': {tag: other, tag + '-r11': release(True)}}, tag + '-r11', state='resume')
run_case({'releases': {tag: other}}, tag + '-r11', run_attempt=2)
run_case({'releases': {tag: other}}, tag + '-r11.2', build_attempt=2, run_attempt=2)
run_case({'releases': {tag: other, tag + '-r11': other}}, None)
run_case({'api_error': 403}, None)
run_case({'api_error': 503}, None)
run_case({'fail_operation': 'upload'}, None)
run_case({'corrupt_download': True}, None)
run_case({'wrong_revision': True}, None)
run_case({}, tag, build_attempt=2, run_attempt=3)

# sudo normally drops caller environment variables. Exercise the exact final
# verification command with a clean environment and a newer resolved lock.
package = (project / 'scripts/package-n1.sh').read_text().replace('\\\n', '')
handoff = 'source "$project/scripts/lib.sh"\nimages=("$project/input.img")\n' + \
          package[package.index('name="immortalwrt-'):]
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    fixture = base / 'project'
    (fixture / 'scripts').mkdir(parents=True)
    release_dir = fixture / 'dist/release'
    release_dir.mkdir(parents=True)
    (fixture / 'input.img').write_bytes(b'test N1 image')
    shutil.copytree(project / 'config', fixture / 'config')
    shutil.copy2(project / 'scripts/lib.sh', fixture / 'scripts/lib.sh')
    (fixture / 'scripts/verify-image.sh').write_text('''#!/bin/bash
set -eu
source "$(dirname "$0")/lib.sh"
printf '%s %s %s\\n' "$FIRMWARE_VERSION" "$KERNEL_RELEASE" "$PACKIT_COMMIT"
''')
    resolved = base / 'resolved.env'
    resolved.write_text('FIRMWARE_VERSION=25.12.3\nKERNEL_RELEASE=6.18.100-flippy-96+\nPACKIT_COMMIT=' + 'b' * 40 + '\n')
    tools = base / 'bin'
    tools.mkdir()
    sudo = tools / 'sudo'
    sudo.write_text('#!/bin/sh\nexec env -i PATH="$PATH" "$@"\n')
    sudo.chmod(0o755)
    env = {**os.environ, 'PATH': str(tools) + ':' + os.environ['PATH'],
           'project': str(fixture), 'N1_SYSTEM': 'immortalwrt',
           'N1_RESOLVED_ENV': str(resolved)}
    for revision, suffix in [('R24', '-R24'), ('R24.2', '-R24.2'), ('local', '')]:
        env['GITHUB_RUN_NUMBER'] = '24' if suffix else ''
        (fixture / 'dist/build-revision.txt').write_text(f'{revision} · 09ffd36\n')
        result = subprocess.run(['bash', '-euc', handoff], env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == '25.12.3 6.18.100-flippy-96+ ' + 'b' * 40
        image = release_dir / f'immortalwrt-25.12.3-n1-6.18.100-flippy-96+{suffix}.img.gz'
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        assert (release_dir / 'SHA256SUMS').read_text() == f'{digest}  {image.name}\n'
        image.unlink()

print('Release titles, image names, checksums, retries and sudo build-lock handoff passed.')
