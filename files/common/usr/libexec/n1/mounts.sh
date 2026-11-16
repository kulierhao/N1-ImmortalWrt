#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV

n1_mountpoints() {
    local nodes points
    nodes=$(lsblk -nr -o PATH,MAJ:MIN "$1") || return 1
    [[ -n "$nodes" ]] || return 1
    # Btrfs mountinfo uses an anonymous device number. Match its source too.
    # Parse fields instead of preserving lsblk's display padding.
    points=$(awk -v nodes="$nodes" '
        BEGIN {
            count=split(nodes, lines, "\n")
            for (i=1; i<=count; i++) {
                split(lines[i], fields)
                if (fields[1] !~ /^\/dev\// || fields[2] !~ /^[0-9]+:[0-9]+$/)
                    exit 1
                sources[fields[1]]=1
                devices[fields[2]]=1
            }
        }
        {
            source=""
            for (i=7; i<=NF; i++)
                if ($i=="-") { source=$(i+2); break }
            if (($3 in devices) || (source in sources))
                print length($5), $5
        }
    ' /proc/self/mountinfo) || return 1
    [[ -n "$points" ]] || return 0
    printf '%s\n' "$points" | sort -rn | cut -d ' ' -f2-
}

n1_unmount_device() {
    local points escaped path
    points=$(n1_mountpoints "$1") || return 1
    while IFS= read -r escaped; do
        [[ -n "$escaped" ]] || continue
        printf -v path '%b' "$escaped"
        [[ "$path" == /* && "$path" != / && "$path" != /boot ]] || return 1
        umount "$path" || return 1
    done <<<"$points"
    points=$(n1_mountpoints "$1") || return 1
    [[ -z "$points" ]]
}
