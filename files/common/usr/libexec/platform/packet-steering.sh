#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
# Use the same policy for netifd reloads and rc.local startup.
mode="${1:-$(uci -q get network.globals.packet_steering)}"
mode="${mode:-1}"

case "$mode" in
    1)
        exec /usr/bin/perl /usr/sbin/balethirq.pl >/dev/null
        ;;
    0|2)
        flows="$(uci -q get network.globals.steering_flows)"
        case "$flows" in
            ''|*[!0-9]*) flows=0 ;;
        esac
        if [ "$mode" = 2 ] && [ "$flows" -gt 0 ]; then
            exec /usr/libexec/network/packet-steering.uc -l "$flows" "$mode"
        fi
        exec /usr/libexec/network/packet-steering.uc "$mode"
        ;;
    *)
        logger -t packet-steering "Unsupported mode: $mode"
        exit 1
        ;;
esac
