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
state=/var/lock/n1-network.subnets
delta=''
trap 'if [ -n "$delta" ]; then rm -rf -- "$delta"; fi' EXIT
# -t isolates our writes but libuci also reads the default delta directory.
# Never commit or revert another caller's staged firewall edits.
check_pending() {
    local pending
    if ! pending=$(uci changes firewall) || [ -n "$pending" ]; then
        rm -f "$state"
        logger -t n1-network 'Firewall changes pending or unavailable, deferring LAN sync'
        return 1
    fi
}
# Never restore factory IP, gateway, DNS or user-selected offloading settings.
if [ -n "$device" ]; then
    sysctl -w "net.ipv4.conf.$device.send_redirects=0" >/dev/null 2>&1 ||
        logger -t n1-network "Interface no longer available: $device"
fi
check_pending
set_field() {
    [ "$(uci -q get "$rule.$1" || true)" != "$2" ] || return 0
    if [ -z "$delta" ]; then
        rm -f "$state"
        delta=$(mktemp -d /var/lock/n1-network.XXXXXX)
    fi
    uci -t "$delta" set "$rule.$1=$2"
}
previous="$(cat "$state" 2>/dev/null || true)"
# Older installations retain the factory label on a keep upgrade.
case "$(uci -q get "$rule.name" || true)" in
    'N1 single-port IPv4 return path') set_field name 'N1 IPv4 Masquerade' ;;
esac
if [ -n "$subnets" ]; then
    # fw4 NAT fields are scalars. A logical network reference expands to all
    # its prefixes, so multiple LAN addresses need no invalid UCI lists.
    set_field src_ip lan
    set_field dest_ip '!lan'
    set_field enabled 1
else
    set_field enabled 0
fi
if [ -n "$delta" ]; then
    check_pending
    uci -t "$delta" commit firewall
fi
# Reload after address changes even when the scalar network reference is
# unchanged. Record only a successfully loaded configuration.
if [ ! -f "$state" ] || [ "$previous" != "$subnets" ]; then
    rm -f "$state"
    /etc/init.d/firewall reload
    if [ -n "$subnets" ]; then
        name="$(uci -q get "$rule.name" || printf '%s' 'N1 IPv4 Masquerade')"
        if ! nft list chain inet fw4 srcnat_lan 2>/dev/null | grep -Fq -- "$name"; then
            logger -t n1-network 'LAN NAT rule missing after firewall reload'
            exit 1
        fi
    fi
    printf '%s\n' "$subnets" > "$state.new"
    mv -f "$state.new" "$state"
fi
