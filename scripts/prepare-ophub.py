#!/usr/bin/env python3
"""Pin Ophub's downloaded resources and retain the selected proxy's user data."""
import os
import re
import sys
from pathlib import Path

project = Path(__file__).resolve().parents[1]
upstream = Path(sys.argv[1]).resolve()
system = os.environ.get('N1_SYSTEM', 'immortalwrt')
assert system in ('openwrt', 'immortalwrt'), 'Unknown system'
pins = dict(line.split('=', 1) for line in (project / 'config/common.env').read_text().splitlines()
            if line and not line.startswith('#'))
repos = {
    'https://github.com/ophub/amlogic-s9xxx-armbian': pins['OPHUB_ARMBIAN_COMMIT'],
    'https://github.com/ophub/u-boot': pins['OPHUB_UBOOT_COMMIT'],
    'https://github.com/ophub/firmware': pins['OPHUB_FIRMWARE_COMMIT'],
    'https://github.com/ophub/luci-app-amlogic': pins['AMLOGIC_SCRIPTS_COMMIT'],
}
assert all(re.fullmatch('[0-9a-f]{40}', sha) for sha in repos.values())
path = upstream / 'remake'
source = path.read_text()
anchor = '    [[ "${clone_ok}" -eq 1 ]] || error_msg "Failed to clone the [ ${git_repo} ] repository."'
assert source.count(anchor) == 1, 'Unknown Ophub dependency download function'
hook = '\n    # N1: use reviewed dependency revisions.\n    local dependency_commit\n    case "${git_repo}" in\n'
for repo, sha in repos.items():
    hook += f'        {repo}) dependency_commit={sha} ;;\n'
hook += '''        *) error_msg "Unpinned dependency repository: ${git_repo}" ;;
    esac
    git -C "${git_path}" fetch --quiet --depth=1 origin "${dependency_commit}" || error_msg "Dependency fetch failed"
    git -C "${git_path}" checkout --quiet --detach "${dependency_commit}" || error_msg "Dependency checkout failed"
    [[ "$(git -C "${git_path}" rev-parse HEAD)" == "${dependency_commit}" ]] || error_msg "Dependency revision mismatch"
'''
# Follow Nikki's keep.d and HomeProxy's conffiles, without copying old code,
# generated runtime configuration or build provenance into the new image.
keep = (['./etc/nikki/profiles/', './etc/nikki/subscriptions/', './etc/nikki/mixin.yaml',
         './etc/nikki/run/providers/rule/', './etc/nikki/run/providers/proxy/'] if system == 'openwrt'
        else ['./etc/homeproxy/certs/', './etc/homeproxy/ruleset/',
              './etc/homeproxy/resources/direct_list.txt', './etc/homeproxy/resources/proxy_list.txt'])
hook += '''    if [[ "${git_repo}" == "https://github.com/ophub/luci-app-amlogic" ]]; then
        python3 - "${git_path}/luci-app-amlogic/root/usr/sbin/openwrt-backup" "${common_files}/etc/amlogic_backup_list.conf" <<'N1_BACKUP'
from pathlib import Path
import re, sys
path = Path(sys.argv[1])
source = path.read_text()
'''
hook += f"keep = {keep!r}\n"
hook += '''matches = re.findall(r"BACKUP_LIST='(.*?)'", source, re.S)
assert len(matches) == 1, 'Unknown Ophub backup list'
original = matches[0].replace(chr(92), '').split()
assert './etc/config/' in original and './etc/shadow' in original, 'Incomplete upstream backup list'
assert all(item.startswith('./') for item in original), 'Unexpected backup pattern'
destination = Path(sys.argv[2])
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(''.join(item + '\\n' for item in dict.fromkeys(original + keep)))
N1_BACKUP
    fi
'''
replacement = anchor + '\n' + hook.rstrip()
if '# N1: use reviewed dependency revisions.' in source:
    assert replacement in source, 'Ophub checkout already patched with different settings'
else:
    path.write_text(source.replace(anchor, replacement))

# Finalize the assembled filesystem before the initial read-only snapshot.
import shlex
source = path.read_text()
anchor = '    # Create initial /etc snapshot'
assert source.count(anchor) == 1, 'Unknown Ophub snapshot boundary'
command = ('    python3 ' + shlex.quote(str(project / 'scripts/finalize-native.py'))
           + ' "${tag_rootfs}" '
           + shlex.quote(str(project / '.work/immortalwrt/rootfs-audit')) + ' '
           + shlex.quote(str(project))
           + ' || error_msg "N1 native finalization failed"\n\n')
assert 'N1 native finalization failed' not in source, 'Fresh upstream checkout required'
path.write_text(source.replace(anchor, command + anchor))
