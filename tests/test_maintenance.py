#!/usr/bin/env python3
"""Exercise backup and recovery failures in temporary directories only."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
project=Path(__file__).resolve().parents[1]
packit=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp); tools=base/'tools'; tools.mkdir()
    def tool(name,content):
        p=tools/name; p.write_text(content);p.chmod(0o755)
    tool('sync','#!/bin/sh\nexit 0\n')
    tool('sleep','#!/bin/sh\nexit 0\n')
    tool('reboot','#!/bin/sh\necho reboot > "$REBOOT_PROOF"\n')
    tool('id','#!/bin/sh\necho 0\n')
    tool('btrfs', '''#!/usr/bin/env python3
import os,sys,shutil
from pathlib import Path
a=sys.argv[1:]
if a[0]=='property': print('ro=true')
elif a[:2]==['subvolume','snapshot']:
    if os.environ.get('FAIL_SNAPSHOT')=='1': sys.exit(1)
    shutil.copytree(a[2],a[3])
elif a[:2]==['subvolume','delete']: shutil.rmtree(a[2])
else: sys.exit(1)
''')
    env={**os.environ,'PATH':str(tools)+':'+os.environ['PATH'],'REBOOT_PROOF':str(base/'reboot')}
    # Run actual firstboot, redirecting every absolute system path to this fixture.
    recovery=(project/'files/common/sbin/firstboot').read_text()
    for fail in (True,False):
        case=base/('fail' if fail else 'success');case.mkdir()
        (case/'etc').mkdir();(case/'etc/current').write_text('current')
        (case/'snapshot').mkdir();(case/'snapshot/factory').write_text('factory')
        script=recovery.replace('/.snapshots/etc-000',str(case/'snapshot')).replace('/etc',str(case/'etc')).replace('cd /\n','cd "'+str(case)+'"\n')
        r=subprocess.run(['bash','-c',script],input='yes\n',text=True,capture_output=True,
            env={**env,'FAIL_SNAPSHOT':'1' if fail else '0'})
        if fail:
            assert r.returncode!=0 and (case/'etc/current').exists()
            assert not (base/'reboot').exists()
        else:
            assert r.returncode==0 and (case/'etc/factory').exists(),r.stderr
            assert (base/'reboot').exists();(base/'reboot').unlink()
    source=base/'backup-script';shutil.copyfile(packit/'files/openwrt-backup',source)
    subprocess.run(['python3',str(project/'scripts/clean-backup.py'),str(source)],check=True)
    subprocess.run(['bash','-n',str(source)],check=True)
    s=source.read_text();a=s.index('backup() {');b=s.index('\nrestore() {',a)
    block=s[a:b].replace('cd /','cd "$LIVE"')
    live=base/'live';live.mkdir();(live/'settings').write_text('configuration')
    backup=base/'output';backup.mkdir()
    header='error_msg() { echo "$*" >&2; exit 1; };\n'
    settings={**env,'LIVE':str(live),'BACKUP_DIR':str(backup),'BACKUP_FILE':str(backup/'config.tar.gz'),'BACKUP_LIST':'./settings ./optional-missing'}
    r=subprocess.run(['bash','-c',header+block+'\nbackup'],env=settings,capture_output=True,text=True)
    assert r.returncode==0,r.stderr
    subprocess.run(['tar','-tzf',str(backup/'config.tar.gz')],check=True,stdout=subprocess.DEVNULL)
    # A real tar failure cannot overwrite the previous valid backup.
    previous=(backup/'config.tar.gz').read_bytes()
    tool('tar','#!/bin/sh\nexit 2\n')
    r=subprocess.run(['bash','-c',header+block+'\nbackup'],env=settings,capture_output=True)
    assert r.returncode!=0 and (backup/'config.tar.gz').read_bytes()==previous
# Execute only the confirmation block: no device discovery or disk commands.
s=(project/'files/common/usr/sbin/n1-install').read_text()
a=s.index("printf '是否开始安装")
b=s.index('export N1_INSTALL_MODE',a)
block=s[a:b]+'echo START\n'
for value in ['yes\n','no\n','\n','YES\n','other\n','']:
    r=subprocess.run(['sh','-c',block],input=value,text=True,capture_output=True)
    assert ('START' in r.stdout)==(value=='yes\n')
print('Recovery snapshot failure, successful reset, optional backup paths and tar failure checks passed.')
