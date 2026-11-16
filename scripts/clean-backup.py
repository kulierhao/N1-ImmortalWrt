#!/usr/bin/env python3
"""Check backup and restore results before reporting success."""
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
s = s.replace('#!/bin/bash\n', '#!/bin/bash\n# SPDX-FileCopyrightText: 2026 SpadesV (backup checks)\n', 1)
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
    if ! (umask 077; tar czpf "$temporary" -- "${paths[@]}"); then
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
s = s.replace(old, '''        tar tzf "${BACKUP_FILE}" >/dev/null || error_msg "备份文件损坏，未执行恢复"
        tar xzpf "${BACKUP_FILE}" \\
            --exclude='./etc/fstab' --exclude='etc/fstab' \\
            --exclude='./etc/config/fstab' --exclude='etc/config/fstab' \\
            --exclude='./etc/rc.local' --exclude='etc/rc.local' \\
            --exclude='./etc/n1-build/*' --exclude='etc/n1-build/*' \\
            --exclude='./usr/*' --exclude='usr/*' \\
            --exclude='./bin/*' --exclude='bin/*' \\
            --exclude='./sbin/*' --exclude='sbin/*' \\
            --exclude='./lib/*' --exclude='lib/*' \\
            --exclude='./etc/init.d/*' --exclude='etc/init.d/*' \\
            --exclude='./etc/uci-defaults/*' --exclude='etc/uci-defaults/*' \\
            || error_msg "恢复失败，已停止自动重启"
        sync || error_msg "恢复同步失败，已停止自动重启"
''')
p.write_text(s)
