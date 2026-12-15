#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Stable channel / integrity / version-matching resolver regression tests."""
import base64
import importlib.util
import sys
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import hashlib
import io
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

project = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project / 'scripts'))
from kernel_archive import verify_inner
spec = importlib.util.spec_from_file_location(
    "resolver", project / "scripts/resolve-upstreams.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

# Exercise the same renderer used to generate both the router and CI copies.
import runpy
metadata = runpy.run_path(str(project / 'scripts/build_metadata.py'))
with tempfile.TemporaryDirectory() as tmp:
    lock = Path(tmp) / 'resolved.env'
    inputs = {'KERNEL_VERSION': '6.12.121', 'KERNEL_RELEASE': '6.12.121-flippy-95+o',
              'KERNEL_SHA256': 'f'*64, 'PACKIT_COMMIT': 'b'*40, 'FIRMWARE_VERSION': '25.12.3',
              'IMAGEBUILDER_NAME': 'builder.tar.zst', 'IMAGEBUILDER_BASE': 'https://example.org',
              'IMAGEBUILDER_SHA256': 'a'*64, 'CARBON_PACKAGE_VERSION': '1.2.4-r1'}
    data = ''.join(f'{k}={v}\n' for k,v in inputs.items())
    lock.write_text(data)
    settings = metadata['effective'](project / 'config', 'immortalwrt', lock)
    assert inputs.items() <= settings.items() and settings['CPU_GOVERNOR'] == 'schedutil'
    for bad in [data + 'KERNEL_VERSION=6.18.66\n', data + 'CPU_GOVERNOR=ondemand\n',
                data + 'KEY=$(invalid)\n', data.replace('KERNEL_VERSION=6.12.121\n', '')]:
        lock.write_text(bad)
        try:
            metadata['effective'](project / 'config', 'immortalwrt', lock)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted invalid metadata")


def asset(repo, tag, name, rev="a"*64):
    return {"name": name,
            "browser_download_url": f"https://github.com/{repo}/releases/download/{tag}/{name}",
            "size": 1000, "digest": "sha256:" + rev}

official = """<a href="25.12-SNAPSHOT/">snapshot</a><a href="25.12.0/">zero</a>
<a href="25.12.2/">stable</a><a href="25.12.3/">new</a>
<a href="26.01.0/">another major</a>"""
filename = "immortalwrt-imagebuilder-25.12.3-armsr-armv8.Linux-x86_64.tar.zst"
checksums = "b"*64 + " *" + filename + "\n"
private = Ed25519PrivateKey.generate()
key = b'Ed12345678' + private.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)
def signed(data):
    return "untrusted comment: fixture\n" + base64.b64encode(
        key[:10] + private.sign(data.encode())).decode() + "\n"
module.verify_checksums(checksums, signed(checksums), key)
for data, signature, pub in [
        (checksums + ' ', signed(checksums), key), (checksums, '', key),
        (checksums, signed(checksums), module.RELEASE_KEY),
        (checksums, "untrusted comment: test\n#bad\n", key),
        (checksums, signed(checksums), key[:-1] + bytes([key[-1] ^ 1]))]:
    try:
        module.verify_checksums(data, signature, pub)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted unverified release checksums")
try:
    module.select_firmware(official, "25.12.4", checksums)
except ValueError:
    pass
else:
    raise AssertionError("Accepted an index older than the project baseline")
chosen = module.select_firmware(official, "25.12.2", checksums)
assert chosen["FIRMWARE_VERSION"] == "25.12.3"
assert chosen["IMAGEBUILDER_SHA256"] == "b"*64
assert module.select_packit({"commit": {"sha": "c"*40}}) == "c"*40
for bad in (checksums[:-3], "no imagebuilder", checksums + checksums):
    try:
        module.select_firmware(official, "25.12.2", bad)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted missing, ambiguous or unverified ImageBuilder")
try:
    module.select_packit({"commit": {"sha": "master"}})
except ValueError:
    pass
else:
    raise AssertionError("Accepted moving Flippy ref without a resolved commit")

kernel = {"tag_name": "kernel_flippy", "draft": False, "prerelease": False,
          "assets": [asset("ophub/kernel", "kernel_flippy", v + ".tar.gz")
                     for v in ("6.12.200", "6.18.100", "6.19.105", "6.18.99",
                               "6.18.101-rc1", "6.18.102-rk35xx", "6.1.99", "6.1.100",
                               "6.10.900", "6.12.99", "6.1.101-rc1")]}
selected = module.select_kernel(kernel)
assert selected["version"] == "6.18.100"
assert selected["sha256"] == "a"*64
for series, latest in (("6.12", "6.12.200"), ("6.18", "6.18.100")):
    picked = module.select_kernel(kernel, series)
    assert picked["version"] == latest
    assert picked["url"] == f"https://github.com/ophub/kernel/releases/download/kernel_flippy/{latest}.tar.gz"
    other_series = [entry for entry in kernel["assets"] if not entry["name"].startswith(series + ".")]
    for unusable in (dict(kernel, assets=other_series), dict(kernel, tag_name="kernel_stable"),
                     dict(kernel, draft=True)):
        try:
            module.select_kernel(unusable, series)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Accepted unavailable Flippy series: {series}")
for unsupported in ("", "6", "6.1", "6.10", "6.19", "6.1.*"):
    try:
        module.select_kernel(kernel, unsupported)
    except ValueError:
        pass
    else:
        raise AssertionError(f"Accepted unsupported kernel series: {unsupported}")
kernel["assets"][1]["digest"] = None
try:
    module.select_kernel(kernel)
except ValueError:
    pass
else:
    raise AssertionError("Accepted unverified latest kernel")
kernel["assets"][1]["digest"] = "sha256:" + "a"*64
kernel["prerelease"] = True
try:
    module.select_kernel(kernel)
except ValueError:
    pass
else:
    raise AssertionError("Accepted prerelease kernel")
kernel["prerelease"] = False
try:
    module.select_kernel({**kernel, "assets": [kernel["assets"][0], kernel["assets"][2]]})
except ValueError:
    pass
else:
    raise AssertionError("Fell back to a different kernel series")

carbon = {"tag_name": "v1.1.6", "draft": False, "prerelease": False,
          "assets": [asset("mrjoechen/luci-theme-carbon", "v1.1.6",
                           "luci-theme-carbon-1.1.6-r1.apk"),
                     asset("mrjoechen/luci-theme-carbon", "v1.1.6",
                           "carbon-apk.pem", module.CARBON_KEY_SHA256)]}
selected = module.select_carbon(carbon)
assert selected["package_version"] == "1.1.6-r1"
assert selected["apk"]["sha256"] == "a"*64
carbon["assets"][1]["digest"] = "sha256:" + "b"*64
try:
    module.select_carbon(carbon)
except ValueError:
    pass
else:
    raise AssertionError("Accepted rotated Carbon signing key")
carbon["assets"][1]["digest"] = "sha256:" + module.CARBON_KEY_SHA256
carbon["assets"].append(dict(carbon["assets"][0]))
try:
    module.select_carbon(carbon)
except ValueError:
    pass
else:
    raise AssertionError("Accepted duplicate Carbon APK")
carbon["assets"].pop()
carbon["prerelease"] = True
try:
    module.select_carbon(carbon)
except ValueError:
    pass
else:
    raise AssertionError("Accepted prerelease Carbon")


with tempfile.TemporaryDirectory() as temp:
    archive = Path(temp) / "kernel.tar.gz"
    def make(names):
        with tarfile.open(archive, "w:gz") as handle:
            for name in names:
                info = tarfile.TarInfo(f'{version}/{name}')
                info.size = 0
                handle.addfile(info)
    version = "6.18.100"
    def members(release):
        return [f"boot-{release}.tar.gz", f"modules-{release}.tar.gz",
                f"dtb-amlogic-{release}.tar.gz", "sha256sums"]

    for suffix in ("+", "+o"):
        release = version + "-flippy-96" + suffix
        make(members(release))
        assert module.kernel_release(archive, version) == release

    release = version + "-flippy-96+"
    names = members(release)
    for bad in (names + [names[0]], names + ['../stray'], names + ['other/' + names[0]],
                names + ['./sha256sums'], members(version + "-flippy-96"), members(version + "-flippy-96+other"),
                members("6.18.99-flippy-96+"), names + [f"boot-{version}-flippy-97+.tar.gz"],
                [names[0], "modules-6.18.99-flippy-96+.tar.gz", *names[2:]]):
        make(bad)
        try:
            module.kernel_release(archive, version)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Accepted ambiguous or mismatched archive: {bad}")
    make(names[:-2] + ["sha256sums"])
    try:
        module.kernel_release(archive, version)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted kernel without N1 DTB")

parts = {name: b'data' for name in names[:-1]}
lines = [hashlib.sha256(data).hexdigest() + '  ' + name for name, data in parts.items()]
verify_inner(dict(parts, sha256sums='\n'.join(lines).encode()), parts)
for bad in (lines[:-1], lines + lines[:1], [], ['0' * 64 + '  ' + names[0]] + lines[1:]):
    try:
        verify_inner(dict(parts, sha256sums='\n'.join(bad).encode()), parts)
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted invalid inner checksums')


def http_error(code):
    return HTTPError("https://example.invalid", code, "fixture", {}, None)


# Transient requests may recover. Permanent errors and bad integrity never do.
with patch.object(module.time, "sleep"), patch.object(
        module.urllib.request, "urlopen",
        side_effect=[http_error(503), URLError("temporary"), io.BytesIO(b'{"ok":true}')]) as request:
    assert module.read_response("https://example.invalid", {}, as_json=True) == {"ok": True}
    assert request.call_count == 3
for failure in (http_error(404), http_error(403)):
    with patch.object(module.time, "sleep"), patch.object(
            module.urllib.request, "urlopen", side_effect=failure) as request:
        try:
            module.read_response("https://example.invalid", {})
        except HTTPError as error:
            assert error.code == failure.code
        else:
            raise AssertionError("Accepted permanent HTTP error")
        assert request.call_count == 1
with patch.object(module.time, "sleep"), patch.object(
        module.urllib.request, "urlopen", side_effect=http_error(429)) as request:
    try:
        module.read_response("https://example.invalid", {})
    except HTTPError:
        pass
    else:
        raise AssertionError("Retried forever or accepted rate limit")
    assert request.call_count == 4

with tempfile.TemporaryDirectory() as temp:
    target = Path(temp) / "kernel.tar.gz"
    payload = b"complete kernel fixture"
    entry = {"url": "https://example.invalid/kernel.tar.gz", "size": len(payload),
             "sha256": hashlib.sha256(payload).hexdigest()}
    with patch.object(module.time, "sleep"), patch.object(
            module.urllib.request, "urlopen",
            side_effect=[io.BytesIO(payload[:4]), io.BytesIO(payload)]) as request:
        module.download(entry, target)
        assert request.call_count == 2
    assert target.read_bytes() == payload
    assert not target.with_suffix(".gz.partial").exists()
    with patch.object(module.urllib.request, "urlopen") as request:
        module.download(entry, target)
        request.assert_not_called()
    target.unlink()
    with patch.object(module.urllib.request, "urlopen", return_value=io.BytesIO(b"x" * len(payload))) as request:
        try:
            module.download(entry, target)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted a bad kernel checksum")
        assert request.call_count == 1
    assert not target.exists() and not target.with_suffix(".gz.partial").exists()

print("Stable resolution, bounded network retries and fail-closed download checks passed.")
