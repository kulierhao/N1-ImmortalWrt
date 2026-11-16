#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Check native row insertion and LuCI catalog interoperability fixtures."""
import importlib.util
import struct
import tempfile
from pathlib import Path
project=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('status',project/'scripts/customize-status.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
# Values obtained with the upstream LuCI C sfh_hash implementation.
for text,expected in [('Maintainer',404612684),('维护者',3644034647),('Power off',3951482974),('确认关机',1238665336)]:
    assert m.sfh(text.encode())==expected
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);path=root/'www/luci-static/resources/view/status/include/10_system.js'
    path.parent.mkdir(parents=True);(root/'etc/n1-build').mkdir(parents=True)
    original="var fields = [\n    _('Firmware Version'), boardinfo.release,\n    _('Kernel Version'), boardinfo.kernel,\n    _('Local Time'), systeminfo.localtime,\n    _('CPU usage (%)'), cpuusage.cpuusage\n];\n"
    path.write_text(original);m.customize(root)
    result=path.read_text()
    assert result.index("_('Kernel Version')") < result.index("_('Firmware Maintainer')") < result.index("_('Local Time')")
    assert "boardinfo.kernel" in result and 'cpuusage.cpuusage' in result
    assert result.count("'SpadesV'")==1
    blob=(root/'usr/lib/lua/luci/i18n/n1.zh-cn.lmo').read_bytes()
    offset=struct.unpack('>I',blob[-4:])[0]
    entries=[struct.unpack('>IIII',blob[i:i+16]) for i in range(offset,len(blob)-4,16)]
    key,plural,start,length=next(e for e in entries if e[0]==m.sfh(b'Firmware Maintainer'))
    assert plural==1 and blob[start:start+length].decode()=='固件维护'
    assert "href: 'https://github.com/spadesv/N1-ImmortalWrt'" in result
    assert "rel: 'noopener noreferrer'" in result
print('Native row placement and standard LuCI translation catalog checks passed.')
