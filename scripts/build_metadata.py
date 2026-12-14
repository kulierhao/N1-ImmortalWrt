#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Render the effective N1 configuration as literal, unique assignments."""
import re
import sys
from pathlib import Path


def read_settings(path):
    values = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        if not re.fullmatch(r'[A-Z][A-Z0-9_]*=[A-Za-z0-9_./:+~-]+', line):
            raise ValueError(f'Invalid assignment in {path.name}')
        key, value = line.split('=', 1)
        if key in values:
            raise ValueError(f'Duplicate {key} in {path.name}')
        values[key] = value
    return values


def effective(config, system, lock):
    values = read_settings(config / 'common.env')
    values.update(read_settings(config / system / 'build.env'))
    resolved = read_settings(lock)
    required = {'FIRMWARE_VERSION', 'IMAGEBUILDER_BASE', 'IMAGEBUILDER_NAME',
                'IMAGEBUILDER_SHA256', 'KERNEL_RELEASE', 'KERNEL_VERSION',
                'KERNEL_SHA256', 'PACKIT_COMMIT'}
    if not required <= resolved.keys() or (values.keys() & resolved.keys()) != required:
        raise ValueError('Incomplete build lock or unexpected override')
    values.update(resolved)
    values['N1_SYSTEM'] = system
    return values


if __name__ == '__main__':
    settings = effective(Path(__file__).resolve().parents[1] / 'config', sys.argv[1], Path(sys.argv[2]))
    for name, value in settings.items():
        print(f'{name}={value}')
