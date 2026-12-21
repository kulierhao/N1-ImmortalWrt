#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
gh api "repos/${GH_REPO}/releases?per_page=100" --paginate | jq -s . > "$RUNNER_TEMP/n1-releases.json"
python3 - "$RUNNER_TEMP/n1-releases.json" >> "$GITHUB_OUTPUT" <<'PY'
import json, os, re, sys

series, kind = os.environ['KERNEL_SERIES'], os.environ['UPDATE_TYPE']
if series != '6.18' or kind not in ('大版本更新', '小版本更新'):
    sys.exit('内核系列或更新类型无效。')
with open(sys.argv[1]) as stream:
    pages = json.load(stream)
if not pages or not all(isinstance(page, list) for page in pages):
    sys.exit('无法核对已发布版本。')
pattern = re.compile(r'immortalwrt-[0-9]+\.[0-9]+\.[0-9]+-' + re.escape(series) +
                     r'-[0-9]{8}-r([1-9][0-9]*)(?:\.([1-9][0-9]*))?')
current = re.compile(r'immortalwrt-[0-9]+\.[0-9]+\.[0-9]+-r([1-9][0-9]*)(?:\.([1-9][0-9]*))?'
                     r'-6\.18\.[0-9]+-flippy-[0-9]+\+o?')
# r26 starts the single-kernel series. Only public stable releases advance it.
major, minor = 25, 0
run_marker = f"<!-- n1-build: n1-firmware-{os.environ['GITHUB_RUN_ID']}-"
for page in pages:
    for item in page:
        if item['draft'] or item['prerelease']:
            continue
        match = current.fullmatch(item['tag_name']) or pattern.fullmatch(item['tag_name'])
        if match:
            if os.environ['GITHUB_JOB'] in ('build', 'revision') and run_marker in (item.get('body') or ''):
                sys.exit('本次构建已发布。如需发布新版本，请发起新的构建。')
            major, minor = max((major, minor), tuple(map(int, match.groups('0'))))
if major == 25 or kind == '大版本更新':
    number = str(major + 1)
else:
    number = f'{major}.{minor + 1}'
print(f'base={major}.{minor}')
print(f'number={number}')
PY
