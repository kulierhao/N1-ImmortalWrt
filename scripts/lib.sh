#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
# Each entry point loads the same hardware pins and selected distribution.
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
N1_SYSTEM=${N1_SYSTEM:-immortalwrt}
case "$N1_SYSTEM" in
    immortalwrt) ;;
    *) echo "Unknown system: $N1_SYSTEM" >&2; return 1 ;;
esac
export N1_SYSTEM
source "$project/config/common.env"
source "$project/config/$N1_SYSTEM/build.env"
# The build invocation pins latest stable upstreams once. Local offline tests
# use the reviewed baseline configuration when no resolved lock is selected.
if [[ -n "${N1_RESOLVED_ENV:-}" ]]; then
    [[ -s "$N1_RESOLVED_ENV" ]] || {
        echo "Upstream version lock missing: $N1_RESOLVED_ENV" >&2
        return 1
    }
    source "$N1_RESOLVED_ENV"
fi
