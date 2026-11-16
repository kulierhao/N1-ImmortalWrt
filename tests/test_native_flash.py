#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Guard the stock backup/flash page without changing its backup functions."""
import importlib.util
from pathlib import Path

project = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "disable_generic_sysupgrade", project / "scripts/disable-generic-sysupgrade.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

source = """
handleBackup() {}
handleRestore() {}
handleBackupSave() {}
render() {
\t\to = s.option(form.SectionValue, 'actions', form.NamedSection, 'actions', 'actions', _('Backup'), '');
\t\to = s.option(form.SectionValue, 'actions', form.NamedSection, 'actions', 'actions', _('Restore'), '');

\t\to = s.option(form.SectionValue, 'actions', form.NamedSection, 'actions', 'actions', _('Flash new firmware image'),
\t\t\thas_sysupgrade ? _('Upload a sysupgrade-compatible image') : _('Unsupported'));
\t\tss = o.subsection;
\t\tif (has_sysupgrade) {
\t\t\to = ss.option(form.Button, 'sysupgrade', _('Image'));
\t\t\to.onclick = L.bind(this.handleSysupgrade, this, storage_size, has_rootfs_data);
\t\t}

\t\ts = m.section(form.NamedSection, 'config', 'config', _('Configuration'), '');
}
"""
updated = module.disable_generic_flash(source)
assert "_('Backup')" in updated and "_('Restore')" in updated
assert "handleBackupSave()" in updated
assert "form.NamedSection, 'config'" in updated
assert "Flash new firmware image" not in updated
assert "form.Button, 'sysupgrade'" not in updated
assert "handleSysupgrade, this" not in updated
assert updated == module.disable_generic_flash(source)

for damaged in (
    source.replace("_('Flash new firmware image')", "_('Different image label')"),
    source.replace("s = m.section(form.NamedSection, 'config'", "s = m.section(form.NamedSection, 'other'"),
    source + source[source.index(module.FLASH_START):source.index(module.CONFIG_START)],
):
    try:
        module.disable_generic_flash(damaged)
    except ValueError:
        pass
    else:
        raise AssertionError("Unknown or duplicated LuCI flash layout was accepted")

print("Native LuCI backup/restore preserved; generic firmware flashing removed safely.")
