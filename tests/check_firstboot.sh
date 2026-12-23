#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Run only inside a fresh, disposable copy of the packaged factory tree.
set -eu
[ -f /fixture/firstboot-test ] && [ ! -e /proc/self ] || exit 1
mkdir -p /tmp/.uci /tmp/lock
printf "config system\n option hostname 'ImmortalWrt'\n option zonename 'UTC'\n option timezone 'GMT0'\nconfig timeserver 'ntp'\n" >/etc/config/system
printf "config globals 'globals'\nconfig interface 'lan'\n" >/etc/config/network
# Keep the actual boot loop and configuration scripts. Hardware discovery,
# service management and the system clock do not belong to this chroot.
mv /etc/uci-defaults /fixture/defaults
mkdir /etc/uci-defaults
for name in 30_luci-theme-bootstrap 30_luci-theme-carbon 99-default-settings 99-default-settings-chinese zz-spadesv-led zz-spadesv-n1; do
    cp "/fixture/defaults/$name" /etc/uci-defaults/
done
for name in system homeproxy n1-hardware sing-box; do
    printf '#!/bin/sh\nexit 0\n' >"/etc/init.d/$name"
    chmod +x "/etc/init.d/$name"
done
sed -n '/^uci_apply_defaults() {$/,/^}$/p' /etc/init.d/boot >/fixture/apply.sh
. /fixture/apply.sh
apply_defaults() (
    set +eu
    uci_apply_defaults || exit 1
    [ -z "$(ls /etc/uci-defaults)" ]
)
expect() {
    actual=$(uci -q get "$1") || actual=
    [ "$actual" = "$2" ] || { echo "$1 expected $2, got $actual" >&2; exit 1; }
}
apply_defaults
# Exercise real sysupgrade -l on a disposable system without eMMC.
mkdir /etc/n1-demo
echo /etc/n1-demo/ >/lib/upgrade/keep.d/n1-demo
echo sample >"/etc/n1-demo/with space"
echo /etc/n1-local.conf >>/etc/sysupgrade.conf
echo local >/etc/n1-local.conf
echo original >/etc/n1-unchanged.conf
echo modified >/etc/n1-changed.conf
checksum=$(sha256sum /etc/n1-unchanged.conf)
printf '/etc/n1-unchanged.conf %s\n/etc/n1-changed.conf %s\n' "${checksum%% *}" "${checksum%% *}" > /lib/apk/packages/n1-demo.conffiles_static
paths=$(/usr/libexec/n1/backup --lang=zh-cn list)
for file in etc/config/firewall "etc/n1-demo/with space" etc/n1-local.conf etc/n1-changed.conf; do
    [ "$(printf '%s\n' "$paths" | grep -Fxc "./$file")" = 1 ]
done
for file in etc/config/fstab etc/passwd etc/rc.local etc/n1-unchanged.conf; do
    if printf '%s\n' "$paths" | grep -Fxq "./$file"; then exit 1; fi
done
# Exercise the packaged helper with a real archive, without invoking restore.
upload=/tmp/n1-config.tar.gz
tar -czf "$upload" -C / ./etc/config/firewall
digest=$(sha256sum "$upload")
digest=${digest%% *}
preview=$(/usr/libexec/n1/backup --lang=zh-cn preview "$digest")
[ "$preview" = "./etc/config/firewall
$digest" ]
tar -czf "$upload" -C / ./etc/config/network
if /usr/libexec/n1/backup --lang=en discard "$digest" 2>/dev/null; then exit 1; fi
[ -s "$upload" ]
digest=$(sha256sum "$upload")
/usr/libexec/n1/backup --lang=en discard "${digest%% *}"
[ ! -e "$upload" ]
for key in input output forward; do expect "firewall.@defaults[0].$key" ACCEPT; done
for key in syn_flood synflood_protect flow_offloading_hw fullcone fullcone6; do
    expect "firewall.@defaults[0].$key" 0
done
expect 'firewall.@defaults[0].flow_offloading' 0
expect firewall.n1_bypass_snat.name 'N1 IPv4 Masquerade'
expect firewall.n1_bypass_snat.target MASQUERADE
expect system.n1_logo.sysfs n1:white:status
expect system.n1_logo.default 0
expect system.n1_logo.trigger none
expect network.globals.packet_steering 1
expect network.globals.steering_flows 32768
expect luci.main.mediaurlbase /luci-static/carbon
expect luci.themes.Carbon /luci-static/carbon
expect luci.main.lang zh_cn
expect 'system.@system[0].zonename' Asia/Shanghai
expect 'system.@system[0].timezone' CST-8
uci set 'firewall.@defaults[0].input=REJECT'
uci set 'firewall.@defaults[0].synflood_protect=1'
uci set 'firewall.@defaults[0].flow_offloading=1'
uci set 'firewall.@defaults[0].flow_offloading_hw=1'
uci set 'firewall.n1_bypass_snat.name=Local NAT'
uci rename system.n1_logo=user_logo
uci set system.user_logo.trigger=timer
uci set network.globals.steering_flows=128
uci set luci.main.mediaurlbase=/luci-static/bootstrap
uci commit
# A keep upgrade carries system settings and runs the LED preset again.
cp /fixture/defaults/zz-spadesv-led /etc/uci-defaults/
apply_defaults
expect system.user_logo.trigger timer
if uci -q get system.n1_logo; then exit 1; fi
expect 'firewall.@defaults[0].input' REJECT
expect 'firewall.@defaults[0].synflood_protect' 1
expect 'firewall.@defaults[0].flow_offloading' 1
expect 'firewall.@defaults[0].flow_offloading_hw' 1
expect firewall.n1_bypass_snat.name 'Local NAT'
expect network.globals.steering_flows 128
expect luci.main.mediaurlbase /luci-static/bootstrap
echo 'First-boot preset and persisted user changes passed.'
/bin/bash /fixture/restore-test
