#!/usr/bin/env python3
"""Exercise real archive checks and failure gates without access to disks."""
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

project = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('upgrade', project / 'scripts/create-upgrade.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
commit = 'a' * 40


def archive(path, files):
    with tarfile.open(path, 'w:gz') as stream:
        for name, content in files.items():
            content = content.encode()
            info = tarfile.TarInfo(name); info.size = len(content)
            stream.addfile(info, io.BytesIO(content))


with tempfile.TemporaryDirectory() as temporary:
    work = Path(temporary); factory = work / 'factory'; factory.mkdir()
    archive(factory / 'rootfs.tar.gz', {
        'etc/n1-build/upgrade-abi': '1\n', 'etc/n1-build/source-commit': commit + '\n',
        'etc/config/system': 'fixture\n', 'etc/shadow': 'root::0:0:99999:7:::\nsing-box:!:1:0:99999:7:::\n'})
    archive(factory / 'boot.tar.gz', {'./' + n: ('APPEND=root=UUID=old-root\n' if n == 'uEnv.txt' else 'fixture') for n in [
        'zImage', 'uInitrd', 'dtb/amlogic/meson-gxl-s905d-phicomm-n1.dtb',
        'boot-emmc.ini', 'boot-emmc.cmd', 'boot-emmc.scr', 'uEnv.txt']})
    system_sum = hashlib.sha256((commit + '\n').encode()).hexdigest() + '  etc/n1-build/source-commit\n'
    boot_sum = hashlib.sha256(b'fixture').hexdigest() + '  zImage\n'
    for name, content in [('boot-mode', '0\n'), ('system-files.sha256', system_sum), ('boot-files.sha256', boot_sum)]:
        (factory / name).write_text(content)
    stage = work / 'stage'; stage.mkdir()
    upload = stage / 'firmware.tar'
    module.create(factory, upload, '25.12.2', commit)
    helper = work / 'helper'
    source = (project / 'files/common/usr/libexec/n1/upgrade').read_text()
    helper.write_text(source.removesuffix('main "$@"\n'))
    subprocess.run(['bash', '-n', str(helper)], check=True)
    binary = work / 'bin'; binary.mkdir()
    parser = binary / 'jsonfilter'
    parser.write_text('''#!/usr/bin/env python3
import json, sys
args=sys.argv
print(json.load(open(args[args.index('-i')+1]))[args[args.index('-e')+1][2:]])
''')
    parser.chmod(0o755)
    def inspect(expected, override=''):
        # Source functions but never call layout/install. Device access is replaced
        # by fixed capacities. Any unanticipated destructive command is a failure.
        script = '''source "$1"
stage=$2; upload=$stage/firmware.tar; target=fixture
df() { printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\\nfixture 4194304 0 4194304 0%% /fixture\\n'; }
lsblk() { echo 2147483648; }
mkfs() { exit 99; }; mount() { exit 99; }; reboot() { exit 99; }
''' + override + '\ninspect "$3"\n'
        return subprocess.run(['bash', '-c', script, 'test', str(helper), str(stage), expected],
                              capture_output=True, text=True,
                              env={**os.environ, 'PATH': str(binary) + ':' + os.environ['PATH']})
    digest = hashlib.sha256(upload.read_bytes()).hexdigest()
    result = inspect(digest)
    assert result.returncode == 0, result.stderr
    assert inspect('0' * 64).returncode != 0
    assert inspect('not-a-checksum').returncode != 0
    assert inspect(digest, 'lsblk() { echo 1024; }').returncode != 0
    # A valid checksum does not make a foreign/malformed container acceptable.
    bad = work / 'bad'; bad.mkdir()
    for name in ['rootfs.tar.gz', 'boot.tar.gz', 'boot-mode', 'system-files.sha256', 'boot-files.sha256']:
        (bad / name).write_bytes((factory / name).read_bytes())
    archive(bad / 'rootfs.tar.gz', {'../outside': 'must reject'})
    module.create(bad, upload, '25.12.2', commit)
    assert inspect(hashlib.sha256(upload.read_bytes()).hexdigest()).returncode != 0
    # Execute the actual clean-upgrade function in temporary directories. All
    # disk, snapshot, mount and reboot operations are replaced with file mocks.
    # A failed root copy must leave BOOT untouched; failed BOOT copy must restore
    # the previous boot tree and must not reboot.
    runtime_boot = work / 'live-boot'
    runtime = work / 'runtime-helper'
    runtime_source = re.sub(r'(?<![\w/])/boot(?=[/;\s"\'])', str(runtime_boot), helper.read_text()).replace('/sbin/reboot', 'fixture_reboot')
    start, end = runtime_source.index('preserve() {'), runtime_source.index('\ninstall()')
    oldroot = work / 'old-root'
    selection = runtime_source[start:end].replace('/$path', '"$oldroot"/$path').replace('/etc/shadow', '"$oldroot"/etc/shadow').replace('-C / --', '-C "$oldroot" --')
    runtime.write_text(runtime_source[:start] + selection + runtime_source[end:])
    for name, content in {'etc/config/network': 'custom network\n',
                          'etc/config/homeproxy': 'custom DNS\n',
                          'etc/dropbear/authorized_keys': 'custom SSH key\n',
                          'etc/homeproxy/resources/direct_list.txt': 'custom rule\n',
                          'etc/shadow': 'root:custom-password:1:0:99999:7:::\n',
                          'etc/init.d/old-init': 'must not migrate',
                          'usr/bin/old-program': 'must not migrate'}.items():
        path = oldroot / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(content)
    for mode in ['success', 'keep', 'root-failure', 'boot-failure']:
        import shutil
        if runtime_boot.exists(): shutil.rmtree(runtime_boot)
        runtime_boot.mkdir(); (runtime_boot / 'old-boot').write_text('original')
        for name in ['new-root', 'new-boot', 'boot-backup']:
            shutil.rmtree(stage / name, ignore_errors=True)
        module.create(factory, upload, '25.12.2', commit)
        digest = hashlib.sha256(upload.read_bytes()).hexdigest()
        script = r'''source "$1"
stage=$2; upload=$stage/firmware.tar; target=fixture; inactive=3
disk=fixture; root=old-root; lock=$stage/lock; mkdir -p "$lock"
df() { printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\nfixture 4194304 0 4194304 0%% /fixture\n'; }
lsblk() { [[ "$*" == *MOUNTPOINTS* ]] || echo 2147483648; }
uuidgen() { echo new-root-uuid; }
mkfs.btrfs() { echo formatted >>"$stage/calls"; }
mount() { :; }; umount() { :; }; sync() { :; }; sleep() { :; }
btrfs() {
  if [[ "$1 $2" == 'subvolume create' ]]; then mkdir -p "$3";
  elif [[ "$1 $2" == 'subvolume snapshot' ]]; then cp -a "$4" "$5";
  elif [[ "$1" == property ]]; then echo ro=true;
  else return 90; fi
}
fixture_reboot() { echo reboot >>"$stage/calls"; }
tar() {
  command tar "$@"
}
cp() {
  if [[ "$mode" == boot-failure && "$1" == -R ]]; then return 18; fi
  command cp "$@"
}
mode=$4; oldroot=$5
''' + (r'''
tar() {
  if [[ "$1" == -xzpf && "$2" == "$stage/check/rootfs.tar.gz" ]]; then return 17; fi
  command tar "$@"
}
''' if mode == 'root-failure' else '') + ('\ninstall keep "$3"\n' if mode == 'keep' else '\ninstall clean "$3"\n')
        (stage / 'calls').unlink(missing_ok=True)
        result = subprocess.run(['bash', '-c', script, 'test', str(runtime), str(stage), digest, mode, str(oldroot)],
                                capture_output=True, text=True,
                                env={**os.environ, 'PATH': str(binary) + ':' + os.environ['PATH']})
        assert (stage / 'calls').exists(), result.stderr
        calls = (stage / 'calls').read_text()
        if mode in ['success', 'keep']:
            assert result.returncode == 0, result.stderr
            assert 'reboot' in calls
            assert (runtime_boot / 'boot.ini').read_text() == 'fixture'
            assert 'root=UUID=new-root-uuid' in (runtime_boot / 'uEnv.txt').read_text()
            if mode == 'keep':
                installed = stage / 'new-root'
                assert (installed / 'etc/config/network').read_text() == 'custom network\n'
                assert (installed / 'etc/homeproxy/resources/direct_list.txt').read_text() == 'custom rule\n'
                assert 'root:custom-password:' in (installed / 'etc/shadow').read_text()
                assert 'sing-box:!:' in (installed / 'etc/shadow').read_text()
                assert 'root::' in (installed / '.snapshots/etc-000/shadow').read_text()
                assert not (installed / 'etc/init.d/old-init').exists()
                assert not (installed / 'usr/bin/old-program').exists()
            else:
                assert 'root::' in (stage / 'new-root/etc/shadow').read_text()
        else:
            assert result.returncode != 0, mode
            assert 'reboot' not in calls
            assert (runtime_boot / 'old-boot').read_text() == 'original'
        shutil.rmtree(stage / 'lock', ignore_errors=True)
    module.create(factory, upload, '25.12.2', commit)
    with tarfile.open(upload, 'a') as stream:
        info = tarfile.TarInfo('metadata.json'); info.size = 2
        stream.addfile(info, io.BytesIO(b'{}'))
    assert inspect(hashlib.sha256(upload.read_bytes()).hexdigest()).returncode != 0
    module.create(factory, upload, '25.12.2', commit)
    with tarfile.open(upload, 'a') as stream:
        info = tarfile.TarInfo('/outside'); stream.addfile(info)
    assert inspect(hashlib.sha256(upload.read_bytes()).hexdigest()).returncode != 0
    # GUI is not a disk-image/sysupgrade entry, and preservation excludes old
    # account databases, scripts and binaries.
    preserve = source.split('preserve() {', 1)[1].split('\ninstall()', 1)[0]
    assert 'etc/config/{network,dhcp,firewall,system' in preserve
    assert 'etc/homeproxy/resources/direct_list.txt' in preserve
    assert 'etc/passwd' not in preserve and 'etc/init.d' not in preserve
    assert 'root.shadow' in preserve
    acl = json.loads((project / 'files/common/usr/share/rpcd/acl.d/n1-upgrade.json').read_text())
    assert 'file' not in acl['n1-upgrade']['read']
    # Read-only layout checks against fake proc/sys trees. Replace only the
    # block-device predicate, since no real block devices are used in tests.
    fixture = work / 'layout'
    for name, content in {'proc/device-tree/model': 'Phicomm N1\0',
                          'etc/n1-build/source-commit': commit,
                          'etc/n1-build/upgrade-abi': '1\n',
                          'sys/class/block/mmcblk2/size': '16384000'}.items():
        path = fixture / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(content)
    (fixture / 'sys/block/mmcblk2boot0').mkdir(parents=True)
    (fixture / 'mnt/mmcblk2p4').mkdir(parents=True)
    for part, begin, count in [(1, 131072, 1048576), (2, 1638400, 2621440),
                               (3, 4259840, 2621440), (4, 6881280, 8000000)]:
        directory = fixture / f'sys/class/block/mmcblk2p{part}'; directory.mkdir()
        (directory / 'start').write_text(str(begin)); (directory / 'size').write_text(str(count))
    layout_source = helper.read_text()
    for prefix in ['/proc/', '/sys/', '/etc/n1-build/', '/var/lock']:
        layout_source = layout_source.replace(prefix, str(fixture) + prefix)
    layout_source = layout_source.replace('shared=/mnt/', f'shared={fixture}/mnt/')
    layout_source = layout_source.replace('[[ -b "$target" &&', '[[ 1 == 1 &&')
    layout_helper = work / 'layout-helper'; layout_helper.write_text(layout_source)
    def layout(root='/dev/mmcblk2p2', boot='/dev/mmcblk2p1'):
        (fixture / 'proc/mounts').write_text(f'{root} / btrfs rw 0 0\n{boot} /boot vfat rw 0 0\n/dev/mmcblk2p4 {fixture}/mnt/mmcblk2p4 btrfs rw 0 0\n')
        return subprocess.run(['bash', '-c', '''source "$1"
id() { echo 0; }
lsblk() { if [[ "$*" == *LABEL* ]]; then echo EMMC_BOOT; else echo btrfs; fi; }
layout
''', 'test', str(layout_helper)], capture_output=True, text=True)
    result = layout(); assert result.returncode == 0, result.stderr
    assert layout('/dev/sda2').returncode != 0
    assert layout(boot='/dev/mmcblk1p1').returncode != 0
    (fixture / 'sys/class/block/mmcblk2p3/start').write_text('2000000')
    assert layout().returncode != 0
    (fixture / 'sys/class/block/mmcblk2p3/start').write_text('4259840')
    (fixture / 'etc/n1-build/upgrade-abi').write_text('2')
    assert layout().returncode != 0
print('N1 upgrade validation, capacity, clean upgrade, copy-failure gates and boot restoration passed.')
