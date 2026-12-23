#!/usr/bin/env python3
"""Check backup and restore results before reporting success."""
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
s = s.replace('#!/bin/bash\n', '#!/bin/bash\n# SPDX-FileCopyrightText: 2026 SpadesV (backup checks)\n', 1)
# gen_fstab regenerates the /rom mount entry independently of the installer.
assert s.count('ZSTD_LEVEL=6\n') == 1, 'Unknown backup root compression setting'
s = s.replace('ZSTD_LEVEL=6\n', 'ZSTD_LEVEL=1\n')
a = s.index('# Customize backup list\n')
b = s.index('\nerror_msg() {', a)
s = s[:a] + '''mkdir -p /var/lock || exit 1
exec 9>>/var/lock/n1-upgrade.guard || exit 1
flock -n 9 || { echo "系统维护任务正在进行，请稍后再试" >&2; exit 1; }
if [[ -e "$BACKUP_DIR/.n1-restore" || -L "$BACKUP_DIR/.n1-restore" ]]; then
    echo '配置恢复未完成。请勿重启设备，请检查 /.reserved/.n1-restore。' >&2
    exit 1
fi
# Project configuration paths; no generic application defaults.
backup_list_conf="/etc/amlogic_backup_list.conf"
[[ -s "$backup_list_conf" ]] || { echo "配置备份清单不存在" >&2; exit 1; }
BACKUP_LIST=""
while IFS= read -r line || [[ -n "$line" ]]; do
    line=${line%%#*}
    BACKUP_LIST+="$line "
done <"$backup_list_conf"
''' + s[b:]
a = s.index('    eval tar czf "${BACKUP_FILE}" "${BACKUP_LIST}" 2>/dev/null\n')
b = s.index('\n}\n', a)
s = s[:a] + '''    local -a paths=()
    local pattern path
    # Skip absent optional paths without hiding real tar failures; no eval.
    for pattern in $BACKUP_LIST; do
        while IFS= read -r path; do
            [[ -e "$path" || -L "$path" ]] && paths+=("$path")
        done < <(compgen -G "$pattern" || true)
    done
    [[ ${#paths[@]} -gt 0 ]] || error_msg "没有可备份的文件"
    local temporary="${BACKUP_FILE}.tmp"
    if ! (umask 077; tar --dereference --hard-dereference -czpf "$temporary" -- "${paths[@]}"); then
        rm -f "$temporary"
        error_msg "备份失败，原备份未覆盖"
    fi
    tar tzf "$temporary" >/dev/null || error_msg "备份完整性检查失败"
    mv -f "$temporary" "$BACKUP_FILE" || error_msg "备份保存失败"
    sync || error_msg "备份同步失败"
    echo "备份已保存至 [ ${BACKUP_FILE} ]，请下载并妥善保管。"
    exit 0''' + s[b:]
old = '        tar xzf "${BACKUP_FILE}" 2>/dev/null && sync\n'
assert s.count(old) == 1
s = s.replace(old, '''        n1_restore_config \\
            --exclude='./etc/amlogic_backup_list.conf' --exclude='etc/amlogic_backup_list.conf' \\
            --exclude='./etc/fstab' --exclude='etc/fstab' \\
            --exclude='./etc/config/fstab' --exclude='etc/config/fstab' \\
            --exclude='./etc/rc.local*' --exclude='etc/rc.local*' \\
            --exclude='./etc/rc.common' --exclude='etc/rc.common' \\
            --exclude='./etc/rc.d/*' --exclude='etc/rc.d/*' \\
            --exclude='./boot/*' --exclude='boot/*' \\
            --exclude='./etc/n1-build/*' --exclude='etc/n1-build/*' \\
            --exclude='./usr/*' --exclude='usr/*' \\
            --exclude='./bin/*' --exclude='bin/*' \\
            --exclude='./sbin/*' --exclude='sbin/*' \\
            --exclude='./lib/*' --exclude='lib/*' \\
            --exclude='./etc/init.d/*' --exclude='etc/init.d/*' \\
            --exclude='./etc/uci-defaults/*' --exclude='etc/uci-defaults/*' \\
            || exit 1
        if [[ "$restore_file" != "$BACKUP_FILE" ]]; then
            rm -f "$restore_file" || error_msg "无法清理已恢复的备份"
            trap - EXIT
            if [[ -n "${N1_RESTORE_SHA256:-}" ]]; then
                # Another browser may already have uploaded its own archive.
                /usr/libexec/n1/backup discard "$N1_RESTORE_SHA256" >/dev/null 2>&1 || true
            else
                rm -f "$candidate" || error_msg "无法清理已恢复的备份"
            fi
        fi
''')
# An explicitly uploaded archive takes priority over an older data-partition copy.
old = '''    [ -f "/tmp/upload/${BACKUP_NAME}" ] && mv -f "/tmp/upload/${BACKUP_NAME}" ${BACKUP_FILE}
    [ -f "/mnt/${EMMC_NAME}${PARTITION_NAME}4/${BACKUP_NAME}" ] && mv -f "/mnt/${EMMC_NAME}${PARTITION_NAME}4/${BACKUP_NAME}" ${BACKUP_FILE}
'''
assert s.count(old) == 1
s = s.replace(old, '''    local candidate="$BACKUP_FILE" restore_file="$BACKUP_FILE" tmp
    if [[ -n "${N1_RESTORE_SHA256:-}" ]]; then
        # Never fall back to an unrelated local archive for a LuCI request.
        candidate=/tmp/n1-config.tar.gz
        [[ -f "$candidate" ]] || error_msg "未找到有效的上传归档"
    elif [ -f "/tmp/upload/${BACKUP_NAME}" ]; then
        candidate="/tmp/upload/${BACKUP_NAME}"
    elif [ -f "/mnt/${EMMC_NAME}${PARTITION_NAME}4/${BACKUP_NAME}" ]; then
        candidate="/mnt/${EMMC_NAME}${PARTITION_NAME}4/${BACKUP_NAME}"
    fi
    if [[ "$candidate" == "$BACKUP_FILE" ]]; then
        /usr/libexec/n1/backup check-local >/dev/null || error_msg "备份文件校验失败，未执行恢复"
    else
        # Verify a private copy on the destination filesystem before the
        # atomic rename. A bad upload must not replace the last good backup.
        [[ ! -L "$candidate" ]] || error_msg "备份文件校验失败，未执行恢复"
        tmp=$(mktemp "${BACKUP_FILE}.XXXXXX") || error_msg "上传备份保存失败"
        trap 'rm -f -- "$tmp"' EXIT
        cp "$candidate" "$tmp" || error_msg "上传备份保存失败"
        # Verify the exact bytes tar will read, under the maintenance lock.
        /usr/libexec/n1/backup check-local "$tmp" ${N1_RESTORE_SHA256:+"$N1_RESTORE_SHA256"} >/dev/null ||
            error_msg "备份文件校验失败，未执行恢复"
        restore_file="$tmp"
    fi
''')
old = '    if [ -f "${BACKUP_FILE}" ]; then'
assert s.count(old) == 1
s = s.replace(old, '    if [ -f "$restore_file" ]; then')
old = '        sleep 3\n        reboot\n        exit 0\n'
assert s.count(old) == 1
s = s.replace(old, '''        if [[ "${N1_BACKUP_NO_REBOOT:-0}" != 1 ]]; then
            sleep 3
            reboot
        fi
        exit 0
''')
helper = Path(__file__).with_name('restore-config.sh').read_text()
assert s.count('\ngen_fstab() {') == 1
assert '        cd /\n        n1_restore_config' in s
s = s.replace('        cd /\n        n1_restore_config', '        cd / || exit 1\n        n1_restore_config')
s = s.replace('\ngen_fstab() {', '\n' + helper + '\ngen_fstab() {')
p.write_text(s)
