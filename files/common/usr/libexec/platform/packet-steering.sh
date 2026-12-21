#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
# Both rc.local and netifd use the current LuCI values.
set -e
mode="${1:-$(uci -q get 'network.@globals[0].packet_steering' || true)}"
flows="$(uci -q get 'network.@globals[0].steering_flows' || true)"
flows=${flows:-0}
fail() { logger -t packet-steering "$*"; exit 1; }
case "${mode:-1}" in
    0)
        /usr/libexec/network/packet-steering.uc 0
        echo 0 > /proc/sys/net/core/rps_sock_flow_entries
        exit 0
        ;;
    1|2) ;;
    *) fail "Unsupported mode: $mode" ;;
esac
case "$flows" in *[!0-9]*) fail "Invalid steering_flows: $flows" ;; esac
[ "$flows" -le 65536 ] 2>/dev/null || fail "steering_flows exceeds 65536"
if [ "${mode:-1}" = 1 ]; then
    export N1_RFS_FLOWS="$flows"
    exec /usr/bin/perl /usr/sbin/balethirq.pl >/dev/null
fi

# All-CPU mode uses netifd's queue selection. Read back kernel-rounded sizes.
/usr/libexec/network/packet-steering.uc -l "$flows" 2
total=0
for dev in /sys/class/net/*; do
    [ -e "$dev/device" ] || continue
    set -- "$dev"/lower_*
    [ ! -e "$1" ] || continue
    for queue in "$dev"/queues/rx-*/rps_flow_cnt; do
        [ -f "$queue" ] || continue
        count=$(cat "$queue")
        case "$count" in ''|*[!0-9]*) fail "Invalid queue size: $queue" ;; esac
        if [ "$flows" -eq 0 ]; then
            [ "$count" -eq 0 ] || fail "Cannot clear $queue"
        else
            [ "$count" -ge "$flows" ] || fail "Cannot configure $queue"
        fi
        total=$((total + count))
    done
done
echo "$total" > /proc/sys/net/core/rps_sock_flow_entries
