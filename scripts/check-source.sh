#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for file in scripts/*.sh tests/*.sh; do bash -n "$file"; done
for file in config/*.env config/*/build.env; do
    bash -n "$file"
    # Parse the actual assignment syntax, not just its syntax tree.
    (set -eu; source "$file")
done
while IFS= read -r -d '' file; do
    case "$(head -n 1 "$file")" in
        '#!/bin/sh'*) sh -n "$file" ;;
        '#!/bin/bash'*) bash -n "$file" ;;
    esac
    [[ "$file" != *.js ]] || node --check "$file"
done < <(find files -type f -print0)
python3 - <<'PY'
import ast
import json
import runpy
import sys
from pathlib import Path
import yaml
for path in [*Path('scripts').glob('*.py'), *Path('tests').glob('*.py')]:
    ast.parse(path.read_text(), filename=str(path))
for path in [*Path('files').rglob('*.json'), *Path('config').rglob('*.json')]:
    json.loads(path.read_text())
# PyYAML's YAML 1.1 loader treats `on` as a boolean; BaseLoader preserves it.
w = yaml.load(Path('.github/workflows/build.yml').read_text(), Loader=yaml.BaseLoader)
assert set(w['on']) == {'workflow_dispatch'}, 'Only manual builds are allowed'
inputs = w['on']['workflow_dispatch']['inputs']
assert set(inputs) == {'publish', 'kernel_series', 'update_type'}
update = inputs['update_type']
assert update['type'] == 'choice' and update['required'] == 'true'
assert update['default'] == '正式更新' and update['options'] == ['正式更新', '修订更新']
assert inputs['publish']['default'] == 'false'
selector = inputs['kernel_series']
sys.path.insert(0, str(Path('scripts').resolve()))
resolver = runpy.run_path('scripts/resolve-upstreams.py')
assert selector['type'] == 'choice' and selector['required'] == 'true'
assert selector['default'] == resolver['DEFAULT_KERNEL_SERIES'] == '6.18'
assert selector['options'] == list(resolver['KERNEL_SERIES']) == ['6.18', '6.12']
quality = yaml.load(Path('.github/workflows/quality.yml').read_text(), Loader=yaml.BaseLoader)
pins = next(step for step in quality['jobs']['audit']['steps'] if step.get('id') == 'pins')
assert 'for series in ' + ' '.join(selector['options']) + '; do' in pins['run']
upstream = next(step for step in w['jobs']['build']['steps'] if step.get('id') == 'upstream')
assert upstream['env']['KERNEL_SERIES'] == '${{ inputs.kernel_series }}'
assert 'scripts/resolve-upstreams.py --kernel-series "$KERNEL_SERIES"' in upstream['run']
assert w['jobs']['build']['env']['TZ'] == 'Asia/Shanghai'
assert w['jobs']['build']['outputs']['release_tag'] == '${{ steps.upstream.outputs.release_tag }}'
assert w['jobs']['release']['env']['RELEASE_TAG'] == '${{ needs.build.outputs.release_tag }}'
assert w['jobs']['release']['needs'] == 'build'
assert w['jobs']['release']['if'] == "inputs.publish && github.ref == 'refs/heads/main'"
packages = Path('config/common.packages').read_text() + Path('config/immortalwrt/packages.txt').read_text()
assert 'luci-app-amlogic' not in packages
requested = {pkg for line in packages.splitlines() for pkg in line.partition('#')[0].split()}
assert {'autocore', 'luci-app-homeproxy', 'sing-box', 'kmod-nft-queue', 'kmod-inet-diag',
        'kmod-nft-tproxy', 'kmod-nft-socket', 'kmod-tun', 'kmod-dummy'} <= requested
sys.path.insert(0, 'scripts')
from network_deps import DIRECT, APPS
assert DIRECT <= requested and requested.isdisjoint(APPS)
assert requested.isdisjoint({'nikki', 'luci-app-nikki', 'mihomo', 'mihomo-meta', 'mihomo-alpha'})
assert not Path('scripts/create-upgrade.py').exists()
assert not Path('scripts/clean-updater.py').exists()
assert 'upgrade.tar' not in Path('.github/workflows/build.yml').read_text()
assert Path('files/common/usr/libexec/n1/backup').is_file()
assert Path('files/common/www/luci-static/resources/n1/upgrade.js').is_file()
assert not Path('files/common/usr/share/luci/menu.d/n1-upgrade.json').exists()
assert not Path('files/common/www/luci-static/resources/view/system/n1-upgrade.js').exists()
print('Source syntax, JSON, package selection and manual-only workflow: passed')
PY
