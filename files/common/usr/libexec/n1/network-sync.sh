#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
# Keep the managed return-path rule aligned with LAN's active IPv4 addresses.
# OpenWrt's network library uses unset cache/output variables normally.
set -e
mkdir -p /var/lock
exec 9>/var/lock/n1-network.lock
flock -x 9
. /lib/functions/network.sh
rule=firewall.n1_bypass_snat
subnets=''
device=''
network_get_subnets subnets lan || true
network_get_device device lan || true
changed=0
set_field() {
    [ "$(uci -q get "$rule.$1" || true)" != "$2" ] || return 0
    # A scalar set replaces a legacy list without leaving delete/add deltas.
    uci set "$rule.$1=$2"
    changed=1
}
state=/var/lock/n1-network.subnets
previous="$(cat "$state" 2>/dev/null || true)"
if [ -n "$subnets" ]; then
    # fw4 NAT fields are scalars. A logical network reference expands to all
    # its prefixes, so multiple LAN addresses need no invalid UCI lists.
    set_field src_ip lan
    set_field dest_ip '!lan'
    set_field enabled 1
else
    set_field enabled 0
fi
# Never restore factory IP, gateway, DNS or user-selected offloading settings.
if [ -n "$device" ]; then
    sysctl -w "net.ipv4.conf.$device.send_redirects=0" >/dev/null 2>&1 ||
        logger -t n1-network "Interface no longer available: $device"
fi
if [ "$changed" = 1 ]; then
    uci commit firewall
    # A failed reload must be retried even if the subnet stayed the same.
    rm -f "$state"
fi
# Reload after address changes even when the scalar network reference is
# unchanged. Record only a successfully loaded configuration.
if [ ! -f "$state" ] || [ "$previous" != "$subnets" ]; then
    /etc/init.d/firewall reload
    if [ -n "$subnets" ]; then
        name="$(uci -q get "$rule.name" || printf '%s' 'N1 single-port IPv4 return path')"
        if ! nft list chain inet fw4 srcnat_lan 2>/dev/null | grep -Fq -- "$name"; then
            logger -t n1-network 'LAN NAT rule missing after firewall reload'
            exit 1
        fi
    fi
    printf '%s\n' "$subnets" > "$state"
fi
