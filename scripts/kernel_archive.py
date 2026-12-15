#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify Flippy archive names and checksum coverage before extraction."""
import hashlib
from pathlib import PurePosixPath


def canonical(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or any(ord(c) < 32 for c in name):
        raise ValueError(f'Invalid kernel archive path: {name!r}')
    return str(path)


def regular_files(archive, *, modules=None):
    files, seen, links = {}, set(), set()
    for entry in archive:
        name = canonical(entry.name)
        if name in seen:
            raise ValueError(f'Duplicate kernel archive member: {name}')
        seen.add(name)
        if entry.isdir():
            continue
        if entry.isfile():
            files[name] = entry
        elif modules and entry.issym() and name in (f'{modules}/build', f'{modules}/source'):
            # packit removes these compiler references without following them.
            links.add(name)
        else:
            raise ValueError(f'Unexpected kernel archive member type: {name}')
    if any(name.startswith(link + '/') for name in seen for link in links):
        raise ValueError('Kernel archive contains files below a link')
    return files


def outer_files(archive, version):
    files = {}
    for name, entry in regular_files(archive).items():
        path = PurePosixPath(name)
        if str(path.parent) != version or path.name in files:
            raise ValueError(f'Unexpected Flippy archive layout: {name}')
        files[path.name] = entry
    return files


def verify_inner(data, required):
    checked = set()
    for line in data['sha256sums'].decode().splitlines():
        if not line.strip():
            continue
        digest, value = line.split(maxsplit=1)
        name = canonical(value.removeprefix('*'))
        if name not in data or name in checked or name == 'sha256sums':
            raise ValueError(f'Unexpected or duplicate kernel checksum: {name}')
        if hashlib.sha256(data[name]).hexdigest() != digest:
            raise ValueError(f'Kernel checksum mismatch: {name}')
        checked.add(name)
    if missing := set(required) - checked:
        raise ValueError(f'Missing kernel checksums: {sorted(missing)}')


def read_payload(archive, files, name):
    if name not in files or files[name].size == 0:
        raise ValueError(f'Empty or missing kernel payload: {name}')
    return archive.extractfile(files[name]).read()
