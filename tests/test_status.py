#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Check native row insertion and LuCI catalog interoperability fixtures."""
import importlib.util
import struct
import subprocess
import tempfile
from unittest.mock import patch
from pathlib import Path
project=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('status',project/'scripts/customize-status.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
# Values obtained with the upstream LuCI C sfh_hash implementation.
for text,expected in [('Maintainer',404612684),('维护者',3644034647),('Power off',3951482974),('确认关机',1238665336)]:
    assert m.sfh(text.encode())==expected
source = '09ffd3630ca3b0cbe8bd835a8a3b70f45e4190bf'
for number in ('24', '24.1', '24.2', '24.10', '25'):
    assert m.build_revision(source, number) == f'r{number} · 09ffd36'
assert m.build_revision(source) == '09ffd36'
assert m.build_revision('local-uncommitted') == 'local'
for number, commit in [(n, source) for n in ('0', '024', '24.', '24.0', '24.01', '24.1.2', 'r24', 'R24')] + [('24', 'invalid')]:
    try:
        m.build_revision(commit, number)
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid build identity accepted')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);path=root/'www/luci-static/resources/view/status/include/10_system.js'
    path.parent.mkdir(parents=True);(root/'etc/n1-build').mkdir(parents=True)
    header = root/'usr/share/ucode/luci/template/header.ut'
    header.parent.mkdir(parents=True)
    template = ('{% include(`themes/${theme}/header`); %}\n'
                '<script src="{{ resource }}/luci.js?v=26.298.29275~c84adb9-{{ pkgs_update_time }}"></script>\n')
    header.write_text(template)
    original="var fields = [\n    _('Firmware Version'), boardinfo.release,\n    _('Kernel Version'), boardinfo.kernel,\n    _('Local Time'), systeminfo.localtime,\n    _('CPU usage (%)'), cpuusage.cpuusage\n];\n"
    (root/'etc/n1-build/source-commit').write_text(source + '\n')
    path.write_text(original)
    with patch.dict('os.environ', {'N1_BUILD_NUMBER': '24.10', 'GITHUB_RUN_NUMBER': '38', 'GITHUB_RUN_ATTEMPT': '3'}):
        m.customize(root)
    result=path.read_text()
    assert result.index("_('Kernel Version')") < result.index("_('Firmware Maintainer')") < result.index("_('Local Time')")
    assert "boardinfo.kernel" in result and 'cpuusage.cpuusage' in result
    assert result.count("'SpadesV'")==1
    assert ' (r24.10 · 09ffd36)' in result
    assert (root/'etc/n1-build/build-revision').read_text() == 'r24.10 · 09ffd36\n'
    assert header.read_text() == template.replace('"></script>', '-n1-r24.10-09ffd36"></script>')
    # LuCI uses the version of luci.js on every L.require() request. A cached
    # copy of n1/upgrade.js from the same LuCI package must miss after a reflash.
    def module_url(code, module):
        version = code.split('luci.js?v=', 1)[1].split('"', 1)[0]
        return '/luci-static/resources/' + module + '.js?v=' + version.replace('{{ pkgs_update_time }}', '100')
    next_header = m.version_luci_header(template, 'r25 · 09ffd36')
    for module in ('n1/upgrade', 'view/system/flash'):
        assert len({module_url(code, module) for code in (template, header.read_text(), next_header)}) == 3
    assert 'style:' not in result and 'class:' not in result
    blob=(root/'usr/lib/lua/luci/i18n/n1.zh-cn.lmo').read_bytes()
    offset=struct.unpack('>I',blob[-4:])[0]
    entries=[struct.unpack('>IIII',blob[i:i+16]) for i in range(offset,len(blob)-4,16)]
    key,plural,start,length=next(e for e in entries if e[0]==m.sfh(b'Firmware Maintainer'))
    assert plural==1 and blob[start:start+length].decode()=='固件维护'
    messages = {key: blob[start:start+length].decode() for key, _, start, length in entries}
    for official in ('Firmware Version', 'Reset to defaults', 'Perform reset', 'Rebooting…', 'Continue',
                     'Checking image…', 'Verifying the uploaded image file.', 'Flash image?',
                     'Flashing…', 'Image check failed:', 'Apply backup?',
                     'Keep settings and retain the current configuration',
                     'Click "Generate archive" to download a tar archive of the current configuration files.'):
        assert m.sfh(official.encode()) not in messages
    assert messages[m.sfh(b'Keep the current configuration and password, and reinstall additional packages. If the packages are incompatible, the upgrade will be aborted.')] == \
        '保留当前配置和登录密码，并重新安装额外软件包。如果软件包不兼容，将停止更新。'
    assert messages[m.sfh(b'If cleared, the new firmware defaults will be used. Current settings, password and additional packages will not be retained.')] == \
        '取消勾选将使用新固件的默认配置，不保留当前设置、登录密码及额外安装的软件包。'
    assert m.sfh(b'Do not disconnect power. Keep a bootable USB drive for recovery.') not in messages
    assert "href: 'https://github.com/spadesv/N1-ImmortalWrt'" in result
    assert "rel: 'noopener noreferrer'" in result
    javascript = """
const assert = require('node:assert/strict');
const _ = text => text;
const E = (tag, attributes, children) => ({ tag, attributes, children });
const boardinfo = { release: 'release', kernel: 'kernel' };
const systeminfo = { localtime: 'time' }, cpuusage = { cpuusage: 'cpu' };
""" + result + """
assert.equal(fields[4], 'Firmware Maintainer');
assert.equal(fields[5].tag, 'span');
assert.deepEqual(fields[5].attributes, {});
assert.equal(fields[5].children[0].tag, 'a');
assert.equal(fields[5].children[0].children, 'SpadesV');
assert.equal(fields[5].children[0].attributes.href, 'https://github.com/spadesv/N1-ImmortalWrt');
assert.equal(fields[5].children[1], ' (r24.10 · 09ffd36)');
assert.equal(fields[6], 'Local Time');
"""
    subprocess.run(['node', '-'], input=javascript, text=True, check=True)
print('Native row placement, build-specific LuCI asset URLs, and compiled Chinese catalog checks passed.')
