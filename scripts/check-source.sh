#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for file in scripts/*.sh; do bash -n "$file"; done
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
from pathlib import Path
import yaml
for path in [*Path('scripts').glob('*.py'), *Path('tests').glob('*.py')]:
    ast.parse(path.read_text(), filename=str(path))
for path in [*Path('files').rglob('*.json'), *Path('config').rglob('*.json')]:
    json.loads(path.read_text())
# PyYAML's YAML 1.1 loader treats `on` as a boolean; BaseLoader preserves it.
w = yaml.load(Path('.github/workflows/build.yml').read_text(), Loader=yaml.BaseLoader)
assert set(w['on']) == {'workflow_dispatch'}, 'Only manual builds are allowed'
assert w['on']['workflow_dispatch']['inputs']['publish']['default'] == 'false'
assert w['jobs']['release']['needs'] == 'build'
assert w['jobs']['release']['if'] == "inputs.publish && github.ref == 'refs/heads/main'"
packages = Path('config/common.packages').read_text() + Path('config/immortalwrt/packages.txt').read_text()
assert 'luci-app-amlogic' not in packages
assert 'autocore' in packages
assert not Path('scripts/create-upgrade.py').exists()
assert not Path('scripts/clean-updater.py').exists()
assert 'upgrade.tar' not in Path('.github/workflows/build.yml').read_text()
acl = json.loads(Path('files/common/usr/share/rpcd/acl.d/n1-upgrade.json').read_text())
assert 'exec' in acl['n1-upgrade']['write']['ubus']['file']
assert '/mnt/mmcblk*p4/.n1-upgrade/firmware.img.gz' in acl['n1-upgrade']['write']['file']
print('Source syntax, JSON, package selection and manual-only workflow: passed')
PY
