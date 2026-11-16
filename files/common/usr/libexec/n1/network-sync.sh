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
before="$(uci -q show "$rule" || true)"
if [ -n "$subnets" ]; then
    sources=''
    destinations=''
    for subnet in $subnets; do
        calc="$(/bin/ipcalc.sh "$subnet")" || exit 1
        network="$(printf '%s\n' "$calc" | sed -n 's/^NETWORK=//p')"
        prefix="$(printf '%s\n' "$calc" | sed -n 's/^PREFIX=//p')"
        [ -n "$network" ] && [ -n "$prefix" ] || exit 1
        cidr="$network/$prefix"
        sources="${sources:+$sources }$cidr"
        destinations="${destinations:+$destinations }!$cidr"
    done
    uci -q delete "$rule.src_ip" || true
    uci -q delete "$rule.dest_ip" || true
    for cidr in $sources; do uci add_list "$rule.src_ip=$cidr"; done
    for cidr in $destinations; do uci add_list "$rule.dest_ip=$cidr"; done
    uci set "$rule.enabled=1"
else
    uci set "$rule.enabled=0"
fi
# Never restore factory IP, gateway, DNS or user-selected offloading settings.
if [ -n "$device" ]; then
    sysctl -w "net.ipv4.conf.$device.send_redirects=0" >/dev/null 2>&1 ||
        logger -t n1-network "Interface no longer available: $device"
fi
after="$(uci -q show "$rule" || true)"
if [ "$before" != "$after" ]; then
    uci commit firewall
    /etc/init.d/firewall reload
fi
