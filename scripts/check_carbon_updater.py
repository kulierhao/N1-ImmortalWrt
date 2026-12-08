# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Check the signed, offline APK operations in Carbon's bundled updater."""


def check_carbon_updater(updater, key_dir):
    apk = 'apk --keys-dir "$key_dir" --repositories-file '
    verify = apk + '/dev/null --no-network verify "$package"'
    assert verify in updater, 'Carbon must verify the APK offline with its own key'
    assert '--allow-untrusted' not in updater, 'Carbon updater bypasses APK trust'

    legacy_add = apk + '/dev/null --no-network add "$package"'
    tagged_add = apk + '"$repos" --no-network add "$package"'
    if tagged_add in updater:
        # Carbon 1.2.3 supplies @tags using its bundled empty local index.
        for marker in ('repos=$(apk_repos_file)', '_index="$key_dir/carbon-empty.adb"',
                       '''printf '@%s %s\\n' "$_tag" "$_index" >> "$_file"'''):
            assert marker in updater, f'Carbon local repository handling changed: {marker}'
        index = key_dir / 'carbon-empty.adb'
        assert index.is_file() and index.stat().st_size > 0, 'Missing Carbon offline APK index'
    else:
        assert legacy_add in updater, 'Expected a signed, offline Carbon APK install'
