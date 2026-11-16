#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Keep paired Argon packages pinned and show real APK constraints in LuCI."""
import json
import re
import sys
from pathlib import Path
root = Path(sys.argv[1])
world = root / 'etc/apk/world'
text = world.read_text()
version = sys.argv[2]
for name in ['luci-theme-argon', 'luci-i18n-argon-config-zh-cn']:
    pattern = r'(?m)^' + re.escape(name) + r'(?:[<>=~@].*)?$'
    assert len(re.findall(pattern, text)) == 1, f'Missing world constraint: {name}'
    text = re.sub(pattern, name + '=' + version, text)
world.write_text(text)
# The upstream page compares raw repository versions and ignores world pins.
view = root / 'www/luci-static/resources/view/package-manager.js'
s = view.read_text()


def patch(old, new):
    global s
    pattern = r'\s*'.join(re.escape(part) for part in old.split())
    assert len(re.findall(pattern, s)) == 1, f'Unknown package manager layout: {old[:70]}'
    s = re.sub(pattern, lambda match: new, s)


patch("'require rpc';", "'require rpc';\n\nlet n1PackagePins = {};")
patch("\t\tfs.exec_direct('/usr/libexec/package-manager-call', [ 'list-installed' ])", "\t\tfs.exec_direct('/usr/libexec/package-manager-call', [ 'list-installed' ]),\n\t\tL.resolveDefault(fs.read('/etc/apk/world'), '')")
patch('\t\tparsePackageData(data[2], packages.installed);', '''\t\tparsePackageData(data[2], packages.installed);
        n1PackagePins = {};
        String(data[3] || '').split(/\\n/).forEach(function(line) {
            const match = line.trim().match(/^([a-zA-Z0-9_.+-]+)=([^\\s]+)$/);
            if (match) n1PackagePins[match[1]] = match[2];
        });''')
patch("\t\t\tif (!avail || compareVersion(avail.version, pkg.version) <= 0)", "\t\t\tif (n1PackagePins[name] === inst.version)\n\t\t\t\tcontinue;\n\n\t\t\tif (!avail || compareVersion(avail.version, pkg.version) <= 0)")
patch("\t\t\telse if (isPkgInstalled(inst) && inst.version !== pkg.version)", "\t\t\telse if (isPkgInstalled(inst) && n1PackagePins[name] === inst.version) {\n\t\t\t\tver = truncateVersion(inst.version || '-');\n\t\t\t\tbtn = E('div', { 'class': 'btn cbi-button-neutral', 'disabled': 'disabled' }, _('Pinned version'));\n\t\t\t}\n\t\t\telse if (isPkgInstalled(inst) && inst.version !== pkg.version)")
view.write_text(s)
acl = root / 'usr/share/rpcd/acl.d/luci-app-package-manager.json'
data = json.loads(acl.read_text())
data['luci-app-package-manager']['read']['file']['/etc/apk/world'] = ['read']
acl.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
