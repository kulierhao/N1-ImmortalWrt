#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
set -e
uci -q batch <<'UCI'
set homeproxy.config.routing_mode='bypass_mainland_china'
set homeproxy.config.routing_port=''
set homeproxy.config.proxy_mode='redirect_tproxy'
set homeproxy.config.main_node='nil'
set homeproxy.config.main_udp_node='same'
set homeproxy.config.dns_server='8.8.8.8'
set homeproxy.config.china_dns_server='223.5.5.5'
set homeproxy.config.ipv6_support='0'
set homeproxy.control.lan_proxy_mode='except_listed'
UCI
uci -q delete homeproxy.control.listen_interfaces || true
for dev in $1; do
    uci add_list "homeproxy.control.listen_interfaces=$dev"
done
