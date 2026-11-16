#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Exercise LAN changes with isolated command stubs; never change host networking."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

project = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    def tool(name, content):
        path = base / name
        path.write_text(content)
        path.chmod(0o755)
        return path
    library = tool('network-lib', '''network_get_subnets() {
    [ -n "$__NETWORK_CACHE" ] || __NETWORK_CACHE=loaded
    if [ -z "$TEST_SUBNETS" ]; then unset "$1"; return 1; fi
    export "$1=$TEST_SUBNETS"
}
network_get_device() { device=br-lan; }
''')
    if len(sys.argv) == 2:
        library.write_text(Path(sys.argv[1]).read_text())
        tool('ubus', '#!/bin/sh\nprintf "{}\\n"\n')
        tool('jsonfilter', '''#!/usr/bin/env python3
import os,shlex,sys
expression=sys.argv[sys.argv.index('-e')+1]
name,path=expression.split('=',1)
if path.endswith('.l3_device'): value='br-lan'
elif "['ipv4-address']" in path: value=os.environ['TEST_SUBNETS']
else: sys.exit(2)
if value: print(name+'='+shlex.quote(value))
''')
    tool('uci', '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p=Path(os.environ['TEST_STATE']); state=json.loads(p.read_text())
a=[x for x in sys.argv[1:] if x!='-q']; op=a[0]
if op=='show': print(json.dumps(state,sort_keys=True)); sys.exit(0)
if op=='commit': sys.exit(0)
key,_,value=a[1].partition('=')
if op=='get':
    if key not in state: sys.exit(1)
    print(state[key]); sys.exit(0)
if op=='delete': state.pop(key,None)
elif op=='set': state[key]=value
elif op=='add_list':
    if key.endswith(('.src_ip','.dest_ip')): sys.exit('fw4 NAT fields must not be lists')
    state.setdefault(key,[]).append(value)
else: sys.exit(1)
p.write_text(json.dumps(state))
''')
    reload = tool('reload', '#!/bin/sh\necho reload >> "$TEST_RELOAD"\n')
    tool('sysctl', '#!/bin/sh\nexit 0\n')
    nft = tool('nft', '#!/bin/sh\necho "N1 single-port IPv4 return path"\n')
    script = (project/'files/common/usr/libexec/n1/network-sync.sh').read_text()
    script=script.replace('/var/lock',str(base/'locks'))
    script=script.replace('. /lib/functions/network.sh', '. "'+str(library)+'"')
    script=script.replace('/etc/init.d/firewall reload',str(reload))
    runner=tool('runner',script)
    state=base/'state'; state.write_text('{}'); reloads=base/'reloads'
    env={**os.environ,'PATH':str(base)+':'+os.environ['PATH'],'TEST_STATE':str(state),'TEST_RELOAD':str(reloads)}
    for addresses in ['192.168.2.2/24','192.168.10.2/24','10.20.3.2/23','172.16.1.2/24 10.0.0.2/24']:
        previous=reloads.read_text() if reloads.exists() else ''
        subprocess.run(['sh',str(runner)],env={**env,'TEST_SUBNETS':addresses},check=True)
        assert reloads.read_text()==previous+'reload\n', 'LAN address changes require a firewall reload'
        data=json.loads(state.read_text())
        assert data['firewall.n1_bypass_snat.src_ip']=='lan'
        assert data['firewall.n1_bypass_snat.dest_ip']=='!lan'
        before=reloads.read_text()
        subprocess.run(['sh',str(runner)],env={**env,'TEST_SUBNETS':addresses},check=True)
        assert before==reloads.read_text(), 'Unchanged LAN must not reload firewall'
    tool('sysctl', '#!/bin/sh\nexit 1\n')
    tool('logger', '#!/bin/sh\nexit 0\n')
    subprocess.run(['sh',str(runner)],env={**env,'TEST_SUBNETS':''},check=True)
    assert json.loads(state.read_text())['firewall.n1_bypass_snat.enabled']=='0'
    workers=[subprocess.Popen(['sh',str(runner)],env={**env,'TEST_SUBNETS':'10.0.0.2/24'}) for _ in range(4)]
    assert all(worker.wait()==0 for worker in workers)
    assert json.loads(state.read_text())['firewall.n1_bypass_snat.src_ip']=='lan'
    # A successful reload which omitted the managed rule is still a failure.
    saved=(base/'locks/n1-network.subnets').read_text()
    nft.write_text('#!/bin/sh\necho "unrelated rule"\n')
    failed=subprocess.run(['sh',str(runner)],env={**env,'TEST_SUBNETS':'192.168.50.2/24'},capture_output=True)
    assert failed.returncode!=0
    assert (base/'locks/n1-network.subnets').read_text()==saved
print('LAN subnet changes, multiple addresses, no-op and interface-down checks passed.')
