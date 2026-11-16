#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for file in scripts/*.sh; do bash -n "$file"; done
bash -n files/common/usr/libexec/n1/upgrade
node --check files/common/www/luci-static/resources/view/system/n1-upgrade.js
while IFS= read -r -d '' file; do
    if head -n 1 "$file" | grep -q '^#!/bin/sh'; then sh -n "$file"; fi
done < <(find files -type f -print0)
python3 - <<'PY'
import ast
import json
from pathlib import Path
import yaml
for path in Path('scripts').glob('*.py'):
    ast.parse(path.read_text(), filename=str(path))
for path in Path('files').rglob('*.json'):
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
print('Source syntax, JSON, package selection and manual-only workflow: passed')
PY
