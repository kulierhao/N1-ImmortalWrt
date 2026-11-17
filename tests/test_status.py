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
assert m.build_revision(source, '10', '1') == 'r10 · 09ffd36'
assert m.build_revision(source, '10', '2') == 'r10.2 · 09ffd36'
assert m.build_revision(source, '10', '3') == 'r10.3 · 09ffd36'
assert m.build_revision(source, '11', '1') == 'r11 · 09ffd36'
assert m.build_revision(source) == '09ffd36'
assert m.build_revision('local-uncommitted') == 'local'
for number, attempt, commit in [('0', '1', source), ('10', '', source),
                                ('10', '0', source), ('10', '1', 'invalid')]:
    try:
        m.build_revision(commit, number, attempt)
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid build identity accepted')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);path=root/'www/luci-static/resources/view/status/include/10_system.js'
    path.parent.mkdir(parents=True);(root/'etc/n1-build').mkdir(parents=True)
    original="var fields = [\n    _('Firmware Version'), boardinfo.release,\n    _('Kernel Version'), boardinfo.kernel,\n    _('Local Time'), systeminfo.localtime,\n    _('CPU usage (%)'), cpuusage.cpuusage\n];\n"
    (root/'etc/n1-build/source-commit').write_text(source + '\n')
    path.write_text(original)
    with patch.dict('os.environ', {'GITHUB_RUN_NUMBER': '10', 'GITHUB_RUN_ATTEMPT': '2'}):
        m.customize(root)
    result=path.read_text()
    assert result.index("_('Kernel Version')") < result.index("_('Firmware Maintainer')") < result.index("_('Local Time')")
    assert "boardinfo.kernel" in result and 'cpuusage.cpuusage' in result
    assert result.count("'SpadesV'")==1
    assert ' (r10.2 · 09ffd36)' in result
    assert (root/'etc/n1-build/build-revision').read_text() == 'r10.2 · 09ffd36\n'
    assert 'style:' not in result and 'class:' not in result
    blob=(root/'usr/lib/lua/luci/i18n/n1.zh-cn.lmo').read_bytes()
    offset=struct.unpack('>I',blob[-4:])[0]
    entries=[struct.unpack('>IIII',blob[i:i+16]) for i in range(offset,len(blob)-4,16)]
    key,plural,start,length=next(e for e in entries if e[0]==m.sfh(b'Firmware Maintainer'))
    assert plural==1 and blob[start:start+length].decode()=='固件维护'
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
assert.equal(fields[5].children[1], ' (r10.2 · 09ffd36)');
assert.equal(fields[6], 'Local Time');
"""
    subprocess.run(['node', '-'], input=javascript, text=True, check=True)
print('Native row placement and standard LuCI translation catalog checks passed.')
