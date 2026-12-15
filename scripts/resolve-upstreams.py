#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Resolve current stable N1 build inputs once; write an auditable build lock.

Only the selected Flippy series and currently selected ImmortalWrt stable
maintenance branch are eligible. Pin each resolved input for this build.
"""
import argparse
import base64
import hashlib
import http.client
import json
import os
import re
import sys
import tarfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from kernel_archive import outer_files

PROJECT = Path(__file__).resolve().parents[1]
KERNEL_SERIES = ("6.18", "6.12")
DEFAULT_KERNEL_SERIES = KERNEL_SERIES[0]
FIRMWARE_INDEX = "https://downloads.immortalwrt.org/releases/"
DIGEST = re.compile(r"sha256:([0-9a-f]{64})\Z")
# ImmortalWrt 25.12 usign key, independent of the download mirror.
# immortalwrt/keyring@14e1f88b521f6466dfcc06b055646cfa25e8e02f/usign/467a35c14d7fbc5c
RELEASE_KEY = base64.b64decode("RWRGejXBTX+8XLYq8lHqqiiqkeAmXhfP0JxEleqViajPTJ8d/PVqQsDT")
# Reviewed Carbon APK public key; a rotated key requires manual approval.
CARBON_KEY_SHA256 = "c5187568040b024559e6dddbd752c4661455b0ccfb94a66b013f05eb28ef9a0b"


def retry_network(operation):
    for attempt in range(4):
        try:
            return operation()
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.HTTPException) as error:
            if (isinstance(error, urllib.error.HTTPError) and
                    error.code not in (408, 429, 500, 502, 503, 504)):
                raise
            if attempt == 3:
                raise
        print("Upstream connection interrupted; retrying", file=sys.stderr)
        time.sleep(2 ** attempt)


def read_response(url, headers, *, as_json=False):
    def request():
        with urllib.request.urlopen(
                urllib.request.Request(url, headers=headers), timeout=45) as response:
            payload = response.read()
        return json.loads(payload) if as_json else payload.decode("utf-8")
    return retry_network(request)


def sha256(value):
    match = DIGEST.fullmatch(value or "")
    if not match:
        raise ValueError("Upstream release asset lacks a valid SHA256 digest")
    return match.group(1)


def asset_info(asset, repository, tag):
    name = asset["name"]
    url = asset["browser_download_url"]
    prefix = "https://github.com/" + repository + "/releases/download/" + tag + "/"
    if not url.startswith(prefix) or url[len(prefix):] != name:
        raise ValueError("Unexpected GitHub asset URL: " + url)
    if not isinstance(asset.get("size"), int) or not 0 < asset["size"] < 536870912:
        raise ValueError("Unexpected release asset size: " + name)
    return {"name": name, "url": url, "sha256": sha256(asset.get("digest")),
            "size": asset["size"], "id": asset.get("id")}


def select_kernel(release, series=DEFAULT_KERNEL_SERIES):
    if series not in KERNEL_SERIES:
        raise ValueError(f"Unsupported N1 kernel series: {series}")
    if (release.get("tag_name") != "kernel_flippy" or release.get("draft") or
            release.get("prerelease")):
        raise ValueError("Flippy stable kernel release not available")
    pattern = re.compile(re.escape(series) + r"\.([0-9]+)\.tar\.gz")
    candidates = []
    for asset in release.get("assets", []):
        match = pattern.fullmatch(asset["name"])
        if match:
            candidates.append((int(match.group(1)), asset))
    if not candidates:
        raise ValueError(f"No Flippy {series} kernel asset in stable release")
    patch, asset = max(candidates, key=lambda entry: entry[0])
    result = asset_info(asset, "ophub/kernel", "kernel_flippy")
    result["version"] = f"{series}.{patch}"
    return result


def select_carbon(release):
    """Select one stable signed Carbon APK using the reviewed trust anchor."""
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Carbon stable release unavailable")
    tag = release.get("tag_name", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Invalid Carbon stable release tag")
    version = tag[1:]
    pattern = re.compile(r"luci-theme-carbon-" + re.escape(version) + r"-r([0-9]+)\.apk\Z")
    packages = [a for a in release.get("assets", []) if pattern.fullmatch(a["name"])]
    keys = [a for a in release.get("assets", []) if a["name"] == "carbon-apk.pem"]
    if len(packages) != 1 or len(keys) != 1:
        raise ValueError("Missing or ambiguous Carbon APK/signing key")
    apk = asset_info(packages[0], "mrjoechen/luci-theme-carbon", tag)
    key = asset_info(keys[0], "mrjoechen/luci-theme-carbon", tag)
    if key["sha256"] != CARBON_KEY_SHA256:
        raise ValueError("Carbon signing key changed; manual trust review required")
    revision = pattern.fullmatch(apk["name"]).group(1)
    return {"version": version, "package_version": version + "-r" + revision,
            "apk": apk, "key": key}


def kernel_release(archive, version):
    # Read only archive member names. Do not extract untrusted paths to disk.
    with tarfile.open(archive, "r:gz") as handle:
        names = outer_files(handle, version)
    prefix = "boot-" + version + "-flippy-"
    releases = [
        name.removeprefix("boot-").removesuffix(".tar.gz")
        for name in names if name.startswith(prefix) and name.endswith(".tar.gz")
    ]
    if len(releases) != 1:
        raise ValueError("Kernel archive lacks one unambiguous Flippy boot release")
    found = releases[0]
    if not re.fullmatch(re.escape(version) + r"-flippy-[0-9]+\+o?", found):
        raise ValueError("Unexpected Flippy kernel release name: " + found)
    for name in ("modules-" + found + ".tar.gz",
                 "dtb-amlogic-" + found + ".tar.gz", "sha256sums"):
        if name not in names:
            raise ValueError("Kernel archive missing " + name)
    return found


class IndexLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.extend(value for key, value in attrs if key == "href" and value)


def verify_checksums(checks, signature, key=RELEASE_KEY):
    # The usign wire format is Ed + 8-byte key ID + Ed25519 key/signature.
    lines = signature.splitlines()
    if len(lines) != 2 or not lines[0].startswith("untrusted comment:"):
        raise ValueError("Malformed ImmortalWrt checksum signature")
    signed = base64.b64decode(lines[1], validate=True)
    if (len(key) != 42 or key[:2] != b"Ed" or len(signed) != 74 or signed[:10] != key[:10]):
        raise ValueError("Unrecognized ImmortalWrt release key or signature format")
    try:
        Ed25519PublicKey.from_public_bytes(key[10:]).verify(signed[10:], checks.encode("utf-8"))
    except InvalidSignature as error:
        raise ValueError("Invalid ImmortalWrt checksum signature") from error


def select_firmware(index_html, current_version, sha256sums):
    branch = re.fullmatch(r"([0-9]+\.[0-9]+)\.([0-9]+)", current_version)
    if not branch:
        raise ValueError("Invalid stable ImmortalWrt baseline")
    series = branch.group(1)
    links = IndexLinks()
    links.feed(index_html)
    matches = []
    for value in links.links:
        version = re.fullmatch(re.escape(series) + r"\.([0-9]+)/", value)
        if version:
            matches.append((int(version.group(1)), value[:-1]))
    if not matches:
        raise ValueError("No stable ImmortalWrt release for " + series)
    version = max(matches)[1]
    if max(matches)[0] < int(branch.group(2)):
        raise ValueError("Stable release index is older than the supported baseline")
    base = FIRMWARE_INDEX + version + "/targets/armsr/armv8"
    name = "immortalwrt-imagebuilder-" + version + "-armsr-armv8.Linux-x86_64.tar.zst"
    checks = {}
    for line in sha256sums.splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2:
            digest, filename = fields
            filename = filename.lstrip("*")
            if filename == name:
                if filename in checks or not re.fullmatch(r"[0-9a-f]{64}", digest):
                    raise ValueError("Ambiguous or invalid official ImageBuilder checksum")
                checks[filename] = digest
    if name not in checks:
        raise ValueError("Official ImageBuilder checksum absent for " + version)
    return {
        "FIRMWARE_VERSION": version,
        "IMAGEBUILDER_BASE": base,
        "IMAGEBUILDER_NAME": name,
        "IMAGEBUILDER_SHA256": checks[name],
    }


def select_packit(branch):
    sha = branch.get("commit", {}).get("sha", "")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Invalid upstream Flippy packit revision")
    return sha


def read_text(url):
    if not url.startswith(FIRMWARE_INDEX):
        raise ValueError("Unexpected ImmortalWrt URL")
    headers = {"User-Agent": "N1-ImmortalWrt-build-resolver"}
    return read_response(url, headers)


def api_release(repository, path):
    url = "https://api.github.com/repos/" + repository + "/releases/" + path
    headers = {"User-Agent": "N1-ImmortalWrt-build-resolver",
               "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    return read_response(url, headers, as_json=True)


def api_branch(repository, name):
    url = "https://api.github.com/repos/" + repository + "/branches/" + name
    headers = {"User-Agent": "N1-ImmortalWrt-build-resolver",
               "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    return read_response(url, headers, as_json=True)


def download(asset, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.stat().st_size != asset["size"]:
            raise ValueError("Cached release asset size differs: " + str(destination))
    else:
        temp = destination.with_suffix(destination.suffix + ".partial")
        temp.unlink(missing_ok=True)
        def transfer():
            request = urllib.request.Request(
                asset["url"], headers={"User-Agent": "N1-ImmortalWrt-build-resolver"})
            with urllib.request.urlopen(request, timeout=180) as response, temp.open("wb") as handle:
                digest = hashlib.sha256()
                size = 0
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > asset["size"]:
                        raise ValueError("Downloaded asset exceeds declared size")
                    digest.update(chunk)
                    handle.write(chunk)
            if size != asset["size"]:
                raise http.client.IncompleteRead(b"", asset["size"] - size)
            if digest.hexdigest() != asset["sha256"]:
                raise ValueError("Downloaded asset digest does not match GitHub release metadata")
            temp.replace(destination)
        try:
            retry_network(transfer)
        finally:
            temp.unlink(missing_ok=True)
    with destination.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != asset["sha256"]:
        raise ValueError("Cached asset SHA256 differs: " + str(destination))


def resolve(project=PROJECT, *, kernel_series=DEFAULT_KERNEL_SERIES):
    baseline = (project / "config/immortalwrt/build.env").read_text()
    match = re.search(r"(?m)^FIRMWARE_VERSION=([0-9]+\.[0-9]+\.[0-9]+)$", baseline)
    if not match:
        raise ValueError("Missing supported stable ImmortalWrt release branch")
    links = IndexLinks()
    index = read_text(FIRMWARE_INDEX)
    links.feed(index)
    series = ".".join(match.group(1).split(".")[:2])
    stable = [int(found.group(1)) for link in links.links
              if (found := re.fullmatch(re.escape(series) + r"\.([0-9]+)/", link))]
    if not stable:
        raise ValueError("No stable maintenance release available")
    version = series + "." + str(max(stable))
    sums_url = FIRMWARE_INDEX + version + "/targets/armsr/armv8/sha256sums"
    checks = read_text(sums_url)
    signature = read_text(sums_url + ".sig")
    verify_checksums(checks, signature)
    print("Verified ImmortalWrt", version, "sha256sums with usign key", RELEASE_KEY[2:10].hex())
    firmware = select_firmware(index, match.group(1), checks)
    kernel = select_kernel(api_release("ophub/kernel", "tags/kernel_flippy"), kernel_series)
    carbon = select_carbon(api_release("mrjoechen/luci-theme-carbon", "latest"))
    packit = select_packit(api_branch("unifreq/openwrt_packit", "master"))
    archive = project / ".work" / ("kernel-" + kernel["version"] + ".tar.gz")
    download(kernel, archive)
    release = kernel_release(archive, kernel["version"])
    resolved = {
        **firmware,
        "PACKIT_COMMIT": packit,
        "KERNEL_VERSION": kernel["version"],
        "KERNEL_RELEASE": release,
        "KERNEL_SHA256": kernel["sha256"],
        "CARBON_VERSION": carbon["version"],
        "CARBON_PACKAGE_VERSION": carbon["package_version"],
        "CARBON_APK": carbon["apk"]["name"],
        "CARBON_APK_SHA256": carbon["apk"]["sha256"],
        "CARBON_KEY": carbon["key"]["name"],
        "CARBON_KEY_SHA256": carbon["key"]["sha256"],
    }
    receipt = {
        "resolved_at_utc": datetime.now(timezone.utc).isoformat(),
        "kernel_series": kernel_series,
        "firmware": firmware,
        "checksums": {"url": sums_url, "sha256": hashlib.sha256(checks.encode()).hexdigest(),
                      "usign_key": RELEASE_KEY[2:10].hex(), "signature": signature.splitlines()[1]},
        "packit": {"repository": "unifreq/openwrt_packit", "branch": "master", "commit": packit},
        "kernel": kernel | {"release": release},
        "carbon": carbon,
        "immortalwrt_package_policy": "use native official repositories for the resolved stable release",
        "packit_policy": "resolve latest branch commit, apply N1 adaptations and fail on upstream drift",
    }
    return resolved, receipt


def write_resolution(project, resolved, receipt):
    destination = project / ".work/resolved.env"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("# Resolved once at build start; do not edit.\n" +
                           "".join(key + "=" + value + "\n" for key, value in resolved.items()))
    (project / "dist").mkdir(parents=True, exist_ok=True)
    (project / "dist/resolved-upstreams.json").write_text(
        json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    print("Resolved ImmortalWrt", resolved["FIRMWARE_VERSION"],
          "Flippy", resolved["KERNEL_RELEASE"],
          "packit", resolved["PACKIT_COMMIT"],
          "Carbon", resolved["CARBON_PACKAGE_VERSION"], "(per-build versions and SHA256 locked)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lock N1 build inputs to verified upstream releases.")
    parser.add_argument("--kernel-series", choices=KERNEL_SERIES, default=DEFAULT_KERNEL_SERIES)
    args = parser.parse_args()
    try:
        inputs, metadata = resolve(kernel_series=args.kernel_series)
        write_resolution(PROJECT, inputs, metadata)
    except (KeyError, ValueError, OSError, tarfile.TarError) as error:
        sys.exit("Upstream resolution failed; no firmware will be built: " + str(error))
