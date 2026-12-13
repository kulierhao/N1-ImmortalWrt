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
build_steps = workflow['jobs']['build']['steps']
upstream = next(step for step in build_steps if step.get('id') == 'upstream')
preflight = next(step for step in build_steps if step.get('name') == '校验发布标签')
numbering = next(step for step in build_steps if step.get('id') == 'series_number')
rootfs = next(step for step in build_steps if step.get('run') == 'bash scripts/build-rootfs.sh')
publish = next(step for step in workflow['jobs']['release']['steps'] if step['name'] == '发布正式固件')
assert numbering in workflow['jobs']['release']['steps']
assert workflow['concurrency']['group'] == 'n1-firmware-${{ inputs.kernel_series }}'
for step in (upstream, rootfs):
    assert step['env']['N1_BUILD_NUMBER'] == '${{ steps.series_number.outputs.number }}'
assert publish['env']['NEXT_NUMBER'] == '${{ steps.series_number.outputs.number }}'
for stage in (upstream, preflight, numbering, workflow['jobs']['release']):
    assert stage['env']['KERNEL_SERIES'] == '${{ inputs.kernel_series }}'
kernels = {'6.18': '6.18.67-flippy-95+', '6.12': '6.12.121-flippy-95+o'}
tag = 'immortalwrt-25.12.2-6.18-20261117-r24'
tag_612 = 'immortalwrt-25.12.2-6.12-20261117-r24'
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
    if path.endswith('/tags?per_page=100'):
        assert '--paginate' in args and args[args.index('--jq') + 1] == '.[].name'
        for name in config.get('tags', []):
            print(name)
        sys.exit(0)
    if path.endswith('/releases?per_page=100'):
        assert '--paginate' in args
        print(json.dumps([{'tag_name': 'unrelated'}]))
        rows = [dict(value, tag_name=key) for key, value in config.get('releases', {}).items()]
        print(json.dumps(rows * (2 if config.get('duplicate') else 1)))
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


def fixture_env(base, config, series):
    (base / 'scenario.json').write_text(json.dumps(config))
    tools = base / 'bin'
    tools.mkdir()
    gh = tools / 'gh'
    gh.write_text(mock_gh)
    gh.chmod(0o755)
    return {**os.environ, 'PATH': str(tools) + ':' + os.environ['PATH'],
            'RELEASE_FIXTURE': str(base), 'GH_REPO': 'spadesv/N1-ImmortalWrt',
            'GITHUB_OUTPUT': str(base / 'output'), 'KERNEL_SERIES': series,
            'GITHUB_RUN_NUMBER': '83'}


def next_number(series, tags, api_error=None):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        env = fixture_env(base, {'tags': tags, 'api_error': api_error}, series)
        result = subprocess.run(['bash', '-euc', numbering['run']], cwd=base,
                                env=env, capture_output=True, text=True)
        if api_error:
            assert result.returncode != 0 and not (base / 'output').exists()
            return
        assert result.returncode == 0, result.stderr
        field, number = (base / 'output').read_text().strip().split('=')
        assert field == 'number'
        return number


def check_tag(series, expected, tags=()):
    # Run the actual output and validation steps against an offline upstream lock.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        resolved = base / '.work/resolved.env'
        resolved.parent.mkdir()
        resolved.write_text(f'FIRMWARE_VERSION=25.12.2\nKERNEL_RELEASE={kernels[series]}\n'
                            f'PACKIT_COMMIT={commit}\nCARBON_PACKAGE_VERSION=1.1.6-r1\n')
        output = base / 'output'
        env = {**os.environ, 'KERNEL_SERIES': series, 'BUILD_DATE': '20261117',
               'GITHUB_OUTPUT': str(output), 'GITHUB_REF': 'refs/heads/main',
               'N1_RESOLVED_ENV': str(resolved), 'N1_BUILD_NUMBER': next_number(series, tags)}
        script = upstream['run']
        subprocess.run(['bash', '-euc', script[script.index('source .work/resolved.env'):]],
                       cwd=base, env=env, check=True, capture_output=True)
        generated = dict(line.split('=', 1) for line in output.read_text().splitlines())['release_tag']
        assert generated == expected, generated
        for candidate in (generated, generated.replace(series, '6.1'),
                          generated.replace('20261117', '20260230'), generated.replace(series + '-', '')):
            result = subprocess.run(['bash', '-euc', preflight['run']], cwd=project,
                                    env={**env, 'RELEASE_TAG': candidate}, capture_output=True)
            assert (result.returncode == 0) == (candidate == expected), (candidate, result.stderr)


def run_case(config, selected, state='create', build_attempt=1, run_attempt=1,
             series='6.18', release_tag=tag):
    kernel = config.get('kernel', kernels[series])
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        files = base / 'firmware/release'
        files.mkdir(parents=True)
        number = release_tag.rsplit('-r', 1)[1]
        revision = f'R{number}' if build_attempt == 1 else f'R{number}.{build_attempt}'
        audited_kernel = config.get('audit_kernel', kernel)
        (base / 'firmware/image-audit.txt').write_text(f'Kernel: {audited_kernel}\n')
        identity = config.get('identity', revision)
        (base / 'firmware/build-revision.txt').write_text(f'{identity} · {commit[:7]}\n')
        image = files / f'immortalwrt-25.12.2-n1-{kernel}-{revision}.img.gz'
        if config.get('wrong_revision'):
            image = files / image.name.replace(revision, 'R10')
        image.write_bytes(b'checked firmware fixture')
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        (files / 'SHA256SUMS').write_text(f'{digest}  {image.name}\n')
        (base / 'firmware/build.env').write_text(
            f'FIRMWARE_VERSION=25.12.2\nKERNEL_RELEASE={kernel}\n'
            'CARBON_PACKAGE_VERSION=1.1.6-r1\nN1_DEFAULT_LAN_IP=192.168.5.253\n')
        (base / 'firmware/resolved-package-versions.txt').write_text(
            'luci-app-homeproxy=1.0\nsing-box=1.0\n')
        env = {**fixture_env(base, config, series),
               'GITHUB_SHA': commit, 'GITHUB_RUN_ID': '123', 'GITHUB_RUN_ATTEMPT': str(run_attempt),
               'FIRMWARE_ARTIFACT': f'n1-firmware-123-{build_attempt}',
               'NEXT_NUMBER': config.get('next_number', number), 'RELEASE_TAG': release_tag}
        result = subprocess.run(['bash', '-euo', 'pipefail', '-c', release_script],
                                cwd=base, env=env, capture_output=True, text=True)
        if config.get('reject_before_api'):
            assert result.returncode != 0 and not (base / 'calls.jsonl').exists(), result.stderr
            return
        if config.get('wrong_revision'):
            assert result.returncode != 0 and '固件文件名与构建编号不匹配' in result.stderr
            assert not (base / 'calls.jsonl').exists()
            return
        calls = [json.loads(line) for line in (base / 'calls.jsonl').read_text().splitlines()]
        mutations = [call for call in calls if call[0] == 'release' and call[1] != 'download']
        if selected is None:
            assert result.returncode != 0, config
            assert not any('--draft=false' in call for call in mutations), calls
            if not (config.get('fail_operation') or config.get('corrupt_download')):
                assert not mutations, calls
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
            assert titles == [f'N1 · ImmortalWrt 25.12.2 · Flippy {series} · {revision}'], calls
            latest = '--latest=true' if series == '6.18' else '--latest=false'
            assert latest in mutations[-1], calls
            assert str(image.relative_to(base)) in mutations[-2], calls
        assert any(call[:2] == ['release', 'download'] for call in calls)
        notes = (base / 'release-notes.md').read_text()
        assert kernel in notes
        assert f'<!-- n1-build: n1-firmware-123-{build_attempt} -->' in notes
        for package in ('kmod-nft-queue', 'kmod-nft-socket', 'kmod-dummy'):
            assert f'`{package}`' not in notes, package
        assert '默认地址：`192.168.5.253`' in notes


# Published tags are independent of Actions run numbers and of the other kernel.
legacy = ['immortalwrt-25.12.2-20261213', 'immortalwrt-25.12.2-20261212']
check_tag('6.18', tag, legacy)
check_tag('6.12', tag_612, legacy)
check_tag('6.18', tag, [tag_612])
check_tag('6.12', tag_612, [tag])
tag_25 = tag.replace('-r24', '-r25')
check_tag('6.18', tag_25, [tag, tag_612])
check_tag('6.12', tag_612.replace('-r24', '-r25'), [tag_25, tag_612])
history = [tag_25.replace('25.12.2', '25.12.1') + '.2', tag, tag_612, 'unrelated-r99']
assert next_number('6.18', history) == '26'
assert next_number('6.12', history) == '25'
next_number('6.18', [], api_error=503)

other = release(False, body='previous firmware', source='b' * 40)
run_case({}, tag)
run_case({'releases': {tag_612: other}}, tag)
run_case({'releases': {tag: other}}, tag_612, series='6.12', release_tag=tag_612)
run_case({'releases': {tag: other, tag_612: other}}, tag_25, release_tag=tag_25)
run_case({'reject_before_api': True}, None, release_tag=tag_612)
run_case({'reject_before_api': True, 'kernel': kernels['6.12']}, None)
run_case({'reject_before_api': True, 'audit_kernel': kernels['6.12']}, None)
run_case({'reject_before_api': True, 'identity': 'R83'}, None)
run_case({'reject_before_api': True, 'kernel': '6.120.1-flippy-95+'}, None,
         series='6.12', release_tag=tag_612)
run_case({'releases': {tag: other}}, None)
run_case({'releases': {tag: release(True, body='unrelated draft')}}, None)
run_case({'tags': [tag]}, None)
run_case({'releases': {tag: release(True)}, 'duplicate': True}, None)
run_case({'releases': {tag: release(True, source='b' * 40)}}, None)
run_case({'releases': {tag: release(True)}}, tag, state='resume')
run_case({'releases': {tag: release(False)}, 'next_number': '25'}, tag, state='published')
run_case({'next_number': '25'}, None, run_attempt=2)
run_case({'next_number': '25', 'releases': {tag: release(True)}}, None)
run_case({}, tag, run_attempt=2)
run_case({}, tag + '.2', build_attempt=2, run_attempt=3)
run_case({'api_error': 403}, None)
run_case({'api_error': 503}, None)
run_case({'fail_operation': 'upload'}, None)
run_case({'corrupt_download': True}, None)
run_case({'wrong_revision': True}, None)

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
