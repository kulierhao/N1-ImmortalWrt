#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# SPDX-FileCopyrightText: 2026 SpadesV
"""Resolve current stable N1 build inputs once; write an auditable build lock.

Only the Flippy 6.12 series and currently selected ImmortalWrt stable
maintenance branch are eligible. Pin each resolved input for this build.
"""
import hashlib
import json
import os
import re
import sys
import tarfile
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
KERNEL_BRANCH = "6.12"
FIRMWARE_INDEX = "https://downloads.immortalwrt.org/releases/"
DIGEST = re.compile(r"sha256:([0-9a-f]{64})\Z")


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


def select_kernel(release):
    if (release.get("tag_name") != "kernel_flippy" or release.get("draft") or
            release.get("prerelease")):
        raise ValueError("Flippy stable kernel release not available")
    candidates = []
    for asset in release.get("assets", []):
        match = re.fullmatch(r"6\.12\.(\d+)\.tar\.gz", asset["name"])
        if match:
            candidates.append((int(match.group(1)), asset))
    if not candidates:
        raise ValueError("No Flippy 6.12 kernel asset in stable release")
    patch, asset = max(candidates, key=lambda entry: entry[0])
    result = asset_info(asset, "ophub/kernel", "kernel_flippy")
    result["version"] = "6.12." + str(patch)
    return result


def select_argon(release):
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Argon stable release not available")
    tag = release.get("tag_name", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Unexpected Argon stable version")
    version = tag[1:]
    match_pattern = re.compile(
        r"(luci-theme-argon|luci-i18n-argon-config-zh-cn)-" +
        re.escape(version) + r"-r(\d+)\.apk\Z"
    )
    candidates = {}
    for asset in release.get("assets", []):
        match = match_pattern.fullmatch(asset["name"])
        if match:
            if match.group(1) in candidates:
                raise ValueError("Duplicate Argon package in release")
            candidates[match.group(1)] = (match.group(2), asset)
    if set(candidates) != {"luci-theme-argon", "luci-i18n-argon-config-zh-cn"}:
        raise ValueError("Argon release lacks paired APK v3 packages")
    if candidates["luci-theme-argon"][0] != candidates["luci-i18n-argon-config-zh-cn"][0]:
        raise ValueError("Argon theme and language revisions disagree")
    revision = candidates["luci-theme-argon"][0]
    return {
        "version": version,
        "package_version": version + "-r" + revision,
        "theme": asset_info(candidates["luci-theme-argon"][1],
                            "jerrykuku/luci-theme-argon", tag),
        "zh": asset_info(candidates["luci-i18n-argon-config-zh-cn"][1],
                         "jerrykuku/luci-theme-argon", tag)
    }


def kernel_release(archive, version):
    # Read only archive member names. Do not extract untrusted paths to disk.
    with tarfile.open(archive, "r:gz") as handle:
        names = {Path(m.name).name for m in handle if m.isfile()}
    prefix = "boot-" + version + "-flippy-"
    releases = [
        name.removeprefix("boot-").removesuffix(".tar.gz")
        for name in names if name.startswith(prefix) and name.endswith(".tar.gz")
    ]
    if len(releases) != 1:
        raise ValueError("Kernel archive lacks one unambiguous Flippy boot release")
    found = releases[0]
    if not re.fullmatch(re.escape(version) + r"-flippy-[0-9]+\+o", found):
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
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=45) as response:
        return response.read().decode("utf-8")


def api_release(repository, path):
    url = "https://api.github.com/repos/" + repository + "/releases/" + path
    headers = {"User-Agent": "N1-ImmortalWrt-build-resolver",
               "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=45) as response:
        return json.load(response)


def api_branch(repository, name):
    url = "https://api.github.com/repos/" + repository + "/branches/" + name
    headers = {"User-Agent": "N1-ImmortalWrt-build-resolver",
               "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=45) as response:
        return json.load(response)


def download(asset, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.stat().st_size != asset["size"]:
            raise ValueError("Cached release asset size differs: " + str(destination))
    else:
        temp = destination.with_suffix(destination.suffix + ".partial")
        temp.unlink(missing_ok=True)
        try:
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
            if size != asset["size"] or digest.hexdigest() != asset["sha256"]:
                raise ValueError("Downloaded asset digest does not match GitHub release metadata")
            temp.replace(destination)
        finally:
            temp.unlink(missing_ok=True)
    with destination.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != asset["sha256"]:
        raise ValueError("Cached asset SHA256 differs: " + str(destination))


def resolve(project=PROJECT):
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
    checks = read_text(FIRMWARE_INDEX + version + "/targets/armsr/armv8/sha256sums")
    firmware = select_firmware(index, match.group(1), checks)
    kernel = select_kernel(api_release("ophub/kernel", "tags/kernel_flippy"))
    argon = select_argon(api_release("jerrykuku/luci-theme-argon", "latest"))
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
        "ARGON_VERSION": argon["version"],
        "ARGON_PACKAGE_VERSION": argon["package_version"],
        "ARGON_THEME": argon["theme"]["name"],
        "ARGON_THEME_SHA256": argon["theme"]["sha256"],
        "ARGON_ZH": argon["zh"]["name"],
        "ARGON_ZH_SHA256": argon["zh"]["sha256"],
    }
    receipt = {
        "resolved_at_utc": datetime.now(timezone.utc).isoformat(),
        "kernel_series": KERNEL_BRANCH,
        "firmware": firmware,
        "packit": {"repository": "unifreq/openwrt_packit", "branch": "master", "commit": packit},
        "kernel": kernel | {"release": release},
        "argon": argon,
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
          "Argon", resolved["ARGON_PACKAGE_VERSION"], "(per-build versions and SHA256 locked)")


if __name__ == "__main__":
    try:
        inputs, metadata = resolve()
        write_resolution(PROJECT, inputs, metadata)
    except (KeyError, ValueError, OSError, tarfile.TarError) as error:
        sys.exit("Upstream resolution failed; no firmware will be built: " + str(error))
