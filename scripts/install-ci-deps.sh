#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# GitHub's Ubuntu runners also ship unrelated third-party repositories.
# Restrict only these APT commands, leaving the runner's configuration intact.
set -euo pipefail
sources=/etc/apt/sources.list.d/ubuntu.sources
if [[ ! -s $sources ]]; then
    sources=/etc/apt/sources.list
    grep -Eq '^[[:space:]]*deb[[:space:]]' "$sources" || {
        echo '未找到 Ubuntu 系统软件源。' >&2
        exit 1
    }
fi
options=(-o "Dir::Etc::sourcelist=$sources" -o Dir::Etc::sourceparts=-
         -o Acquire::Retries=3)
sudo apt-get "${options[@]}" update --error-on=any
sudo apt-get "${options[@]}" install -y "$@"
