#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Verify the pinned kernel's bytes, built-ins and actual matching .ko payload."""
import hashlib
import io
import json
import os
import re
import sys
import struct
import tarfile
from pathlib import Path

archive, output = map(Path, sys.argv[1:3])
pins = dict(line.split('=', 1) for line in
            (Path(__file__).resolve().parents[1] / 'config/common.env').read_text().splitlines()
            if line and not line.startswith('#'))
if os.environ.get('N1_RESOLVED_ENV'):
    pins.update(dict(line.split('=', 1) for line in
                     Path(os.environ['N1_RESOLVED_ENV']).read_text().splitlines()
                     if line and not line.startswith('#')))
version, release = pins['KERNEL_VERSION'], pins['KERNEL_RELEASE']
assert hashlib.sha256(archive.read_bytes()).hexdigest() == pins['KERNEL_SHA256'], 'Kernel archive hash mismatch'
with tarfile.open(archive) as outer:
    data = {Path(m.name).name: outer.extractfile(m).read()
            for m in outer if m.isfile()}
for line in data['sha256sums'].decode().splitlines():
    if not line.strip():
        continue
    digest, name = line.split(maxsplit=1)
    name = Path(name.lstrip('*')).name
    assert name in data and hashlib.sha256(data[name]).hexdigest() == digest, f'Inner checksum mismatch: {name}'
with tarfile.open(fileobj=io.BytesIO(data[f'boot-{release}.tar.gz'])) as boot:
    config = boot.extractfile(f'config-{release}').read().decode()
config = dict(line.split('=', 1) for line in config.splitlines() if line.startswith('CONFIG_') and '=' in line)
needed = {'CONFIG_BLK_DEV_LOOP': 'loop', 'CONFIG_NF_TABLES': 'nf_tables', 'CONFIG_NFT_TPROXY': 'nft_tproxy',
          'CONFIG_NFT_SOCKET': 'nft_socket', 'CONFIG_NFT_REDIR': 'nft_redir',
          'CONFIG_NF_TPROXY_IPV4': 'nf_tproxy_ipv4', 'CONFIG_NF_TPROXY_IPV6': 'nf_tproxy_ipv6',
          'CONFIG_NF_SOCKET_IPV4': 'nf_socket_ipv4', 'CONFIG_NF_SOCKET_IPV6': 'nf_socket_ipv6',
          'CONFIG_NFT_MASQ': 'nft_masq', 'CONFIG_TUN': 'tun', 'CONFIG_DUMMY': 'dummy',
          'CONFIG_NETFILTER_NETLINK': 'nfnetlink',
          'CONFIG_NETFILTER_NETLINK_QUEUE': 'nfnetlink_queue',
          'CONFIG_NFT_QUEUE': 'nft_queue',
          'CONFIG_NETLINK_DIAG': 'netlink_diag',
          'CONFIG_NF_FLOW_TABLE': 'nf_flow_table',
          'CONFIG_NF_FLOW_TABLE_INET': 'nf_flow_table_inet',
          'CONFIG_NFT_FLOW_OFFLOAD': 'nft_flow_offload',
          'CONFIG_STMMAC_ETH': 'stmmac', 'CONFIG_DWMAC_MESON': 'dwmac-meson8b',
          'CONFIG_REALTEK_PHY': 'realtek', 'CONFIG_MMC_MESON_GX': 'meson-gx-mmc',
          'CONFIG_USB_STORAGE': 'usb-storage'}

# Evaluate optional network packages against the shipped Flippy kernel, not the
# generic APK kernel. A package record alone cannot supply BPF hooks or BTF.
network_modules = {
    'wireguard': {
        'WIREGUARD': 'wireguard', 'NET_UDP_TUNNEL': 'udp_tunnel',
    },
    'dae': {
        'VETH': 'veth', 'XDP_SOCKETS_DIAG': 'xsk_diag',
        'NET_CLS_BPF': 'cls_bpf', 'NET_ACT_BPF': 'act_bpf',
        'NET_SCH_INGRESS': 'sch_ingress', 'NET_SCH_HFSC': 'sch_hfsc',
        'NET_SCH_HTB': 'sch_htb', 'NET_SCH_TBF': 'sch_tbf',
        'NET_CLS_BASIC': 'cls_basic', 'NET_CLS_FW': 'cls_fw',
        'NET_CLS_ROUTE4': 'cls_route', 'NET_CLS_FLOW': 'cls_flow',
        'NET_CLS_U32': 'cls_u32', 'NET_EMATCH_U32': 'em_u32',
        'NET_ACT_GACT': 'act_gact', 'NET_ACT_MIRRED': 'act_mirred',
        'NET_ACT_SKBEDIT': 'act_skbedit', 'NET_CLS_MATCHALL': 'cls_matchall',
    },
}
network_builtins = {
    'wireguard': ('IPV6',),
    'dae': ('BPF', 'BPF_SYSCALL', 'BPF_JIT', 'CGROUPS', 'KPROBES', 'KPROBE_EVENTS',
            'NET_INGRESS', 'NET_EGRESS', 'NET_CLS_ACT', 'BPF_STREAM_PARSER',
            'DEBUG_INFO', 'DEBUG_INFO_BTF', 'BPF_EVENTS', 'XDP_SOCKETS'),
}


def network_audit(mods, members, feature):
    symbols = network_modules[feature]
    flags = {s: config.get('CONFIG_' + s, 'n') for s in (*network_builtins[feature], *symbols)}
    failures = [s for s in network_builtins[feature] if flags[s] != 'y']
    if feature == 'dae' and config.get('CONFIG_DEBUG_INFO_REDUCED') == 'y':
        failures.append('DEBUG_INFO_REDUCED=y')
    pending = []
    for symbol, name in symbols.items():
        if flags[symbol] == 'm':
            pending.append(name)
        elif flags[symbol] != 'y':
            failures.append(symbol)
    if feature == 'wireguard' and flags['NET_UDP_TUNNEL'] == 'm':
        pending.append('ip6_udp_tunnel')
    index = {name.replace('-', '_'): item for name, item in members.items()}
    checked, hashes = {}, {}
    while pending:
        name = pending.pop().replace('-', '_')
        if name in checked:
            continue
        checked[name] = []
        if name not in index:
            failures.append('missing:' + name)
            continue
        payload = mods.extractfile(index[name]).read()
        hashes[Path(index[name].name).name] = hashlib.sha256(payload).hexdigest()
        if f'vermagic={release} '.encode() not in payload:
            failures.append('vermagic:' + name)
        dep = re.search(rb'\x00depends=([a-zA-Z0-9_,.-]*)\x00', payload)
        if dep is None:
            failures.append('modinfo:' + name)
        elif dep[1]:
            checked[name] = dep[1].decode('ascii').split(',')
            pending.extend(checked[name])
    return {'flags': flags, 'dependencies': checked, 'module_sha256': hashes, 'issues': sorted(failures)}


with tarfile.open(fileobj=io.BytesIO(data[f'modules-{release}.tar.gz'])) as mods:
    members = {Path(m.name).stem: m for m in mods if m.isfile() and m.name.endswith('.ko')}
    network = {key: network_audit(mods, members, key) for key in network_modules}
    for feature, audit in network.items():
        if audit['issues']:
            raise SystemExit(f"{release}: unsupported {feature} dependencies: {audit['issues']}")
    for symbol, module in needed.items():
        assert config.get(symbol) in ('y', 'm'), f'Missing kernel facility: {symbol}'
        if config[symbol] == 'm':
            assert module in members, f'Missing actual .ko: {module}'
            payload = mods.extractfile(members[module]).read()
            assert f'vermagic={release} '.encode() in payload, f'Wrong vermagic: {module}'
    # Btrfs is needed for ROOTFS, the automatic USB expansion and eMMC install.
    btrfs_mode = config.get('CONFIG_BTRFS_FS')
    assert btrfs_mode in ('y', 'm'), 'Pinned Flippy kernel lacks Btrfs support'
    if btrfs_mode == 'm':
        assert 'btrfs' in members, 'Pinned Flippy kernel lacks btrfs.ko'
        payload = mods.extractfile(members['btrfs']).read()
        assert f'vermagic={release} '.encode() in payload, 'Wrong Btrfs module vermagic'
for symbol in ['CONFIG_IP_MULTIPLE_TABLES', 'CONFIG_INET_DIAG', 'CONFIG_DEVTMPFS']:
    assert config.get(symbol) == 'y', f'Missing built-in: {symbol}'
assert config.get('CONFIG_CPU_FREQ_GOV_SCHEDUTIL') == 'y', 'schedutil unavailable'

# Inspect the actual shipped DTB, not merely a moving source branch.
with tarfile.open(fileobj=io.BytesIO(data[f'dtb-amlogic-{release}.tar.gz'])) as dtbs:
    entry = next(m for m in dtbs if Path(m.name).name == 'meson-gxl-s905d-phicomm-n1.dtb')
    blob = dtbs.extractfile(entry).read()
magic, total, off_struct, off_strings = struct.unpack_from('>4I', blob)
assert magic == 0xd00dfeed and total <= len(blob)
stack, props, offset = [], {}, off_struct
while True:
    token, = struct.unpack_from('>I', blob, offset)
    offset += 4
    if token == 1:
        end = blob.index(b'\0', offset)
        stack.append(blob[offset:end].decode())
        offset = (end + 4) & ~3
    elif token == 2:
        stack.pop()
    elif token == 3:
        size, nameoff = struct.unpack_from('>2I', blob, offset)
        offset += 8
        name_end = blob.index(b'\0', off_strings + nameoff)
        name = blob[off_strings + nameoff:name_end].decode()
        props.setdefault('/'.join(stack), {})[name] = blob[offset:offset + size]
        offset = (offset + size + 3) & ~3
    elif token == 4:
        continue
    elif token == 9:
        break
    else:
        raise AssertionError(f'Invalid FDT token: {token}')
assert props['']['model'].rstrip(b'\0') == b'Phicomm N1'
led = next(v for v in props.values() if v.get('label') == b'n1:white:status\0')
assert led.get('default-state') == b'on\0', 'N1 logo is not on by default'
result = {'kernel': release, 'sha256': pins['KERNEL_SHA256'],
          'facilities': {k: config[k] for k in [*needed, 'CONFIG_BTRFS_FS']},
          'network': network,
          'n1_dtb': 'verified model and default-on logo', 'runtime_tested': False}
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result))
