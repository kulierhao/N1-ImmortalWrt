#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Check optional networking dependencies and limit startup modules."""
import re
import sys
from pathlib import Path

DIRECT = {'kmod-wireguard', 'kmod-sched-core', 'kmod-sched-bpf',
          'kmod-xdp-sockets-diag', 'kmod-veth', 'kmod-ipt-nat6',
          'kmod-ipt-extra', 'kmod-ipt-physdev', 'kmod-nf-ipvs', 'kmod-nft-compat'}
APPS = {'wireguard-tools', 'luci-proto-wireguard', 'dae', 'daed', 'luci-app-dae', 'luci-app-daed',
        'docker', 'docker-compose', 'dockerd', 'containerd', 'runc', 'luci-app-dockerman'}
# Only these additional files are supplied by the new packages. Preserve
# existing crypto, TUN, nftables, offload and unrelated startup entries.
ON_DEMAND = {
    # Leave br-netfilter with its official 11-br-netfilter.conf defaults.
    # dockerd installs its own later sysctl override when requested.
    'nf-ipt': 'ip_tables x_tables',
    'nf-ipt6': 'ip6_tables',
    '42-ip6tables': 'ip6t_REJECT ip6table_filter ip6table_mangle',
    '43-ipt-nat6': 'ip6t_NPT ip6table_nat',
    'ipt-core': ('ipt_REJECT iptable_filter iptable_mangle xt_LOG xt_TCPMSS xt_comment '
                 'xt_limit xt_mac xt_mark xt_multiport xt_tcpudp xt_time'),
    'ipt-extra': 'xt_addrtype xt_cgroup xt_owner xt_pkttype xt_quota',
    'ipt-physdev': 'xt_physdev',
    'ipt-conntrack': 'xt_CT xt_conntrack xt_state',
    'ipt-nat': 'iptable_nat xt_MASQUERADE xt_REDIRECT xt_nat',
    'nft-compat': 'nft_compat',
    'wireguard': 'wireguard',
    '09-crypto-kpp': 'kpp',
    '32-udptunnel4': 'udp_tunnel',
    '32-udptunnel6': 'ip6_udp_tunnel',
    '30-veth': 'veth',
    '31-xdp-sockets-diag': 'xsk_diag',
    '70-sched-core': ('act_gact act_mirred act_skbedit cls_basic cls_flow cls_fw cls_matchall '
                      'cls_route cls_u32 em_u32 sch_hfsc sch_htb sch_ingress sch_tbf'),
    '72-sched-bpf': 'act_bpf cls_bpf',
}


def check_defaults(root):
    world = {re.split(r'[=<>~@]', line, 1)[0]
             for line in (root / 'etc/apk/world').read_text().splitlines()}
    assert DIRECT <= world, f'Missing direct network requirements: {DIRECT - world}'
    assert not world & APPS, f'Unexpected network applications: {world & APPS}'
    for path in ('usr/bin/wg', 'usr/bin/dae', 'usr/bin/daed', 'etc/init.d/dae', 'etc/init.d/daed',
                 'lib/netifd/proto/wireguard.sh', 'lib/netifd/proto/wireguard.uc'):
        assert not (root / path).exists(), path
    # Loading br_netfilter must not enable filtering of ordinary LAN traffic.
    defaults = (root / 'etc/sysctl.d/11-br-netfilter.conf').read_text().splitlines()
    for family in ('arp', 'ip', 'ip6'):
        key = f'net.bridge.bridge-nf-call-{family}tables'
        assert [line for line in defaults if line.startswith(key)] == [key + '=0'], key
    assert not (root / 'etc/sysctl.d/12-br-netfilter-ip.conf').exists()
    modules = set(' '.join(ON_DEMAND.values()).split())
    for folder in ('etc/modules.d', 'etc/modules-boot.d'):
        for entry in (root / folder).glob('*'):
            assert entry.name not in ON_DEMAND, f'Unexpected boot entry: {entry}'
            if entry.is_symlink() or not entry.is_file():
                continue
            for line in entry.read_text().splitlines():
                fields = line.partition('#')[0].split()
                if fields:
                    assert fields[0] not in modules, f'Unexpected boot module in {entry}: {fields[0]}'


def prepare(root, manifest):
    installed = {line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
    assert DIRECT <= installed, f'Missing network kmods: {DIRECT - installed}'
    assert not installed & APPS, f'Unexpected optional packages: {installed & APPS}'
    for name, expected in ON_DEMAND.items():
        path = root / 'etc/modules.d' / name
        if not path.exists():
            continue
        assert not path.is_symlink() and sorted(path.read_text().split()) == sorted(expected.split()), path
        path.unlink()
    check_defaults(root)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
