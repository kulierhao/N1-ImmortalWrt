#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Guard the native LuCI appearance and isolate the N1 maintenance backend."""
import importlib.util
from pathlib import Path
import subprocess

project = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "n1_flash", project / "scripts/integrate-native-flash.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

source = """'use strict';
'require view';
'require dom';
'require form';
'require rpc';
'require fs';
'require ui';

const callSystemValidateFirmwareImage = rpc.declare({});
function findStorageSize() {}

const mapdata = { actions: {}, config: {} };
return view.extend({
\tload() { return Promise.resolve([]); },
\thandleBackup(ev) {},
\thandleFirstboot(ev) {},
\thandleRestore(ev) {},
\thandleBlock(hostname, ev) {},
\thandleSysupgrade(ev) {},
\thandleSysupgradeConfirm(ev) {},
\thandleBackupList(ev) {},
\thandleBackupSave(ev) {},
\trender([p_fstat, hostname, procmtd, procpart, procmounts]) {},
\thandleSaveApply: null
});
"""
patched = module.integrate_view(source)
syntax = subprocess.run(['node', '--check', '-'], input=patched,
                        capture_output=True, text=True)
assert syntax.returncode == 0, syntax.stderr
for item in ("'require n1.upgrade as n1Upgrade';",
             "L.bind(n1Upgrade.handleUpload, n1Upgrade)",
             "new form.JSONMap", "form.SectionValue",
             "/usr/libexec/n1/backup", "/etc/amlogic_backup_list.conf",
             "handleRestoreConfirm", "Flash new firmware image"):
    assert item in patched, item
assert "/sbin/sysupgrade" not in patched
assert "handleSysupgradeConfirm" not in patched
assert "handleFirstboot" not in patched
assert "handleBlock" not in patched
for invalid in (
    source.replace("\thandleBlock(", "\thandleOther("),
    source.replace("\thandleBackupList(ev)", "\thandleBackupListX(ev)"),
    source + source[source.index("\thandleRestore(ev) {"):source.index("\thandleBlock(")],
):
    try:
        module.integrate_view(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Unsupported native LuCI layout was accepted")

stock = {"luci-mod-system-flash": {
    "read": {
        "cgi-io": ["backup", "download"],
        "file": {"/sbin/sysupgrade --list-backup": ["exec"],
                 "/lib/upgrade/platform.sh": ["list"]}
    },
    "write": {
        "ubus": {"file": ["exec", "write"], "system": ["validate_firmware_image"]},
        "file": {
            "/sbin/sysupgrade --test /tmp/firmware.bin": ["exec"],
            "/sbin/sysupgrade --restore-backup /tmp/backup.tar.gz": ["exec"],
            "/tmp/firmware.bin": ["write"],
            "/tmp/backup.tar.gz": ["write"],
            "/etc/sysupgrade.conf": ["write"]
        }
    }
}}
acl = module.integrate_acl(stock)["luci-mod-system-flash"]
assert acl["read"]["cgi-io"] == ["download"]
assert "/sbin/sysupgrade --list-backup" not in acl["read"]["file"]
assert acl["write"]["file"]["/usr/libexec/n1/upgrade"] == ["exec"]
assert acl["write"]["file"]["/usr/libexec/n1/backup"] == ["exec"]
assert acl["write"]["file"]["/tmp/n1-config.tar.gz"] == ["write"]
assert acl["write"]["file"]["/etc/amlogic_backup_list.conf"] == ["write"]
assert not any(x.startswith("/sbin/sysupgrade") for x in acl["write"]["file"])
assert "system" not in acl["write"]["ubus"]
print("Stock LuCI form preserved, single N1 backend routing and ACL isolation passed.")
