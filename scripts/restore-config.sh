#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Embedded in openwrt-backup. Caller holds the maintenance lock and has
# validated the archive. All live paths are relative to the restore root.
n1_restore_config() (
    umask 077
    local work="$BACKUP_DIR/.n1-restore" src path meta i
    local started=0 committed=0
    local -a dest=() slots=() existed=() dirs=()

    # Keep the journal across reboots. Never reuse an interrupted restore.
    [[ ! -L "$BACKUP_DIR" ]] && mkdir -m 700 "$work" || exit 1

    finish_restore() {
        local rc=$? failed=0 i slot path
        trap - EXIT
        trap '' HUP INT TERM
        if (( !committed )); then
            if (( started )); then
                echo reverting >"$work/state" || failed=1
            fi
            for ((i=started-1; i>=0; i--)); do
                slot=${slots[i]}
                path=${dest[i]}
                # A failed rename leaves the replacement in the slot.
                [[ ! -e "$slot/new" ]] || continue
                if (( existed[i] )); then
                    mv -fT "$slot/undo" "$path" || failed=1
                else
                    rm -f "$path" || failed=1
                fi
            done
            if (( started )); then sync || failed=1; fi
        fi
        # Do not discard any originals on a failed rollback.
        if (( !failed )); then
            for slot in "${slots[@]}"; do
                rm -rf "$slot" || failed=1
            done
            if (( !committed )); then
                for ((i=${#dirs[@]}-1; i>=0; i--)); do
                    rmdir "${dirs[i]}" || failed=1
                done
            fi
        fi
        if (( failed )) || ! rm -rf "$work"; then
            echo '配置恢复未完成。请勿重启设备，请检查 /.reserved/.n1-restore。' >&2
            exit 1
        fi
        if (( !committed )); then
            if (( started )); then
                echo '配置恢复失败，原配置已恢复，已取消自动重启。' >&2
            else
                echo '恢复失败，已停止自动重启' >&2
            fi
            exit 1
        fi
        exit "$rc"
    }
    trap finish_restore EXIT
    trap 'exit 1' HUP INT TERM

    # Each replacement and its undo links live beside the destination so
    # renames stay on the same filesystem, including Btrfs subvolumes.
    prepare_file() {
        local target=$1 input=$2 slot mode original=0
        [[ ! -L "$target" && ( ! -e "$target" || -f "$target" ) ]] || return 1
        slot=$(mktemp -d "${target%/*}/.n1-restore.XXXXXX") || return 1
        slots+=("$slot")
        dest+=("$target")
        if [[ -f "$target" ]]; then
            ln "$target" "$slot/original" && ln "$target" "$slot/undo" || return 1
            original=1
        fi
        printf 'file\t%s\t%s\t%s\n' "$target" "$slot" "$original" >>"$work/journal" || return 1
        existed+=("$original")
        cp -p "$input" "$slot/new" && cmp -s "$input" "$slot/new" || return 1
        mode=$(stat -c '%u:%g:%a' "$input") || return 1
        [[ "$mode" == "$(stat -c '%u:%g:%a' "$slot/new")" ]]
    }

    mkdir "$work/new" || exit 1
    tar xzpf "$restore_file" -C "$work/new" --numeric-owner "$@" || exit 1
    # find visits parents first. Never follow a link into another directory.
    find "$work/new" -mindepth 1 -print0 >"$work/entries" || exit 1
    : >"$work/journal" || exit 1
    while IFS= read -r -d '' src; do
        path=./${src#"$work/new/"}
        case "$path/" in
            ./.reserved/*|./proc/*|./dev/*|./sys/*|*/.n1-restore.*/*|*$'\n'*|*$'\t'*) exit 1 ;;
        esac
        [[ ! -L "$src" && ! -L "$path" ]] || exit 1
        if [[ -d "$src" ]]; then
            [[ ! -d "$path" ]] || continue
            mkdir -m 700 "$path" || exit 1
            dirs+=("$path")
            printf 'directory\t%s\n' "$path" >>"$work/journal" || exit 1
            meta=$(stat -c '%u:%g' "$src") || exit 1
            chown "$meta" "$path" && chmod "$(stat -c '%a' "$src")" "$path" || exit 1
        else
            [[ -f "$src" ]] && prepare_file "$path" "$src" || exit 1
        fi
    done <"$work/entries"

    # Publishing the validated backup is part of the same operation.
    if [[ "$restore_file" != "$BACKUP_FILE" ]]; then
        prepare_file "$BACKUP_FILE" "$restore_file" || exit 1
    fi
    echo applying >"$work/state" && sync || exit 1
    for i in "${!dest[@]}"; do
        started=$((i+1))
        mv -fT "${slots[i]}/new" "${dest[i]}" || exit 1
    done
    sync && echo committed >"$work/state" && sync || exit 1
    committed=1
)
