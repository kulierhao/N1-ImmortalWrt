#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Keep stock LuCI backup/restore, but remove unsupported generic flashing."""
import sys
from pathlib import Path

FLASH_START = (
    "\n\t\to = s.option(form.SectionValue, 'actions', form.NamedSection, "
    "'actions', 'actions', _('Flash new firmware image'),"
)
CONFIG_START = (
    "\n\t\ts = m.section(form.NamedSection, 'config', 'config', "
    "_('Configuration'),"
)


def disable_generic_flash(source: str) -> str:
    # Check the upstream layout instead of risking a partially patched view.
    if source.count(FLASH_START) != 1 or source.count(CONFIG_START) != 1:
        raise ValueError("Unknown LuCI flash page layout; cannot disable generic flashing")
    start = source.index(FLASH_START)
    end = source.index(CONFIG_START)
    if end <= start:
        raise ValueError("LuCI flash section order changed")
    for marker in ("handleBackup", "handleRestore", "handleBackupSave"):
        if marker not in source:
            raise ValueError(f"LuCI backup functionality missing: {marker}")
    return (
        source[:start]
        + "\n\t\t// N1 uses the separate dual-rootfs upgrade page. Keep backup and restore.\n"
        + source[end:]
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    view = root / "www/luci-static/resources/view/system/flash.js"
    view.write_text(disable_generic_flash(view.read_text()))
