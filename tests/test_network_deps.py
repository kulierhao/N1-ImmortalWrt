#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Check the Flippy on-demand module aliases without inserting any module."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / 'scripts'))
from network_deps import DIRECT, ON_DEMAND, check_defaults, prepare

# Ensure the build removes only the optional autoload entries.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    directory = root / 'etc/modules.d'
    directory.mkdir(parents=True)
    (root / 'etc/apk').mkdir()
    (root / 'etc/apk/world').write_text('\n'.join(sorted(DIRECT)) + '\n')
    (root / 'etc/sysctl.d').mkdir()
    (root / 'etc/sysctl.d/11-br-netfilter.conf').write_text(
        ''.join(f'net.bridge.bridge-nf-call-{family}tables=0\n' for family in ('arp', 'ip', 'ip6')))
    manifest = root / 'manifest'
    manifest.write_text(''.join(f'{p} - 1\n' for p in sorted(DIRECT)))
    for name, modules in ON_DEMAND.items():
        (directory / name).write_text('\n'.join(modules.split()) + '\n')
    (directory / '34-dummy').write_text('dummy numdummies=0\n')
    prepare(root, manifest)
    assert (directory / '34-dummy').read_text() == 'dummy numdummies=0\n'
    assert len(list(directory.iterdir())) == 1
    for name, content in [('etc/modules.d/99-custom', 'wireguard\n'), ('usr/bin/wg', 'wg'),
                          ('etc/sysctl.d/12-br-netfilter-ip.conf', 'net.bridge.bridge-nf-call-iptables=1\n'),
                          ('etc/modules.d/ipt-physdev', 'xt_physdev\n')]:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
        try:
            check_defaults(root)
        except AssertionError:
            pass
        else:
            raise AssertionError(f'Accepted unexpected startup / software: {name}')
        file.unlink()

# Use shipped module indexes and an isolated modprobe configuration. -D only
# displays the dependency plan and never inserts modules into the CI host.
for report in sys.argv[1:]:
    audit = json.loads(Path(report).read_text())
    release = audit['kernel']
    version = release.split('-', 1)[0]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        config = root / 'empty.d'
        config.mkdir()
        modules = root / 'lib/modules'
        modules.mkdir(parents=True)
        with tarfile.open(project / '.work' / f'kernel-{version}.tar.gz') as archive:
            entry = next(m for m in archive if Path(m.name).name == f'modules-{release}.tar.gz')
            raw = archive.extractfile(entry).read()
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            members = [m for m in archive if m.isfile() and
                       (m.name.endswith('.ko') or Path(m.name).name.startswith('modules.'))]
            archive.extractall(modules, members=members, filter='data')
        for feature, symbol, alias, module in [
            ('docker', 'NFT_COMPAT', 'nft-expr-match', 'nft_compat'),
            ('docker', 'NETFILTER_XT_MATCH_PHYSDEV', 'ipt_physdev', 'xt_physdev'),
            ('docker', 'NETFILTER_XT_MATCH_ADDRTYPE', 'ip6t_addrtype', 'xt_addrtype'),
            ('wireguard', 'WIREGUARD', 'rtnl-link-wireguard', 'wireguard'),
            ('dae', 'VETH', 'rtnl-link-veth', 'veth'),
            ('dae', 'NET_SCH_INGRESS', 'net-sch-clsact', 'sch_ingress'),
            ('dae', 'NET_CLS_BPF', 'net-cls-bpf', 'cls_bpf'),
            ('dae', 'NET_ACT_BPF', 'net-act-bpf', 'act_bpf'),
        ]:
            if audit['network'][feature]['flags'][symbol] == 'y':
                continue
            plan = subprocess.check_output(['modprobe', '-D', '-i', '-C', str(config),
                                            '-d', str(root), '-S', release, alias], text=True)
            assert f'/{module}.ko' in plan, (release, alias, plan)
            print(f'{release}: {alias} -> {module}.ko')
