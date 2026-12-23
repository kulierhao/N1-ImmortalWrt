#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Exercise only the installed restore function in a disposable factory copy.
set -eu
[[ -f /fixture/firstboot-test && ! -e /proc/self ]] || exit 1
mkdir -p /fixture/config-test/{saved,source/etc/config,live/etc/config}
cd /fixture/config-test
sed -n '/^n1_text() {$/,/^}$/p; /^n1_restore_config() ($/,/^)$/p' /usr/sbin/openwrt-backup >helper
source ./helper
BACKUP_DIR=$PWD/saved
BACKUP_FILE=$BACKUP_DIR/backup
restore_file=$PWD/incoming
echo old >"$BACKUP_FILE"
echo new >source/etc/config/network
chmod 600 source/etc/config/network
tar czf "$restore_file" -C source ./etc
cd live
echo old >etc/config/network
chmod 640 etc/config/network
sync() { :; }
mv() {
    if [[ $3 == "$BACKUP_FILE" ]]; then
        [[ $(cat etc/config/network) == new ]] && touch ../injected
        return 1
    fi
    command mv "$@"
}
if N1_LANG=en n1_restore_config 2>../failure; then exit 1; fi
[[ -e ../injected && $(cat etc/config/network) == old && $(stat -c %a etc/config/network) == 640 ]]
grep -Fq 'The original configuration was restored.' ../failure
[[ ! -e "$BACKUP_DIR/.n1-restore" && $(cat "$BACKUP_FILE") == old ]]
unset -f mv
n1_restore_config
cmp "$restore_file" "$BACKUP_FILE"
[[ $(cat etc/config/network) == new && $(stat -c %a etc/config/network) == 600 ]]
echo 'ARM64 restore and rollback passed.'
