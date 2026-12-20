#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

fail() { echo "$1" >&2; exit 1; }
[[ "$CANDIDATE" =~ ^(r[1-9][0-9]*(\.[1-9][0-9]*)?)-([1-9][0-9]*)-([1-9][0-9]*)$ ]] || fail '请复制构建摘要中的完整测试包编号。'
revision=${BASH_REMATCH[1]}
run=${BASH_REMATCH[3]}
attempt=${BASH_REMATCH[4]}
name="N1-ImmortalWrt-$CANDIDATE-test"
api="repos/$GH_REPO/actions"
gh api "$api/runs/$run/artifacts?name=$name" > artifacts.json
jq -e --arg name "$name" '
    [.artifacts[] | select(.name == $name and .expired == false)] | length == 1
' artifacts.json >/dev/null || fail '测试包不存在、已过期或编号重复。'
gh api "$api/runs/$run" > run.json
jq -e --arg repo "$GH_REPO" --argjson id "$run" '
    .id == $id and .path == ".github/workflows/build.yml" and
    .event == "workflow_dispatch" and .head_branch == "main" and
    .head_repository.full_name == $repo and .conclusion == "success" and
    (.head_sha | test("^[0-9a-f]{40}$"))
' run.json >/dev/null || fail '请使用 main 分支成功构建的测试包。'
sha=$(jq -r .head_sha run.json)
[[ $(jq -r .run_attempt run.json) == "$attempt" ]] || fail '该构建已重新运行，请重新验收测试包。'
gh run download "$run" --name "$name" --dir firmware
tag=$(cat firmware/candidate.txt)
[[ $tag =~ ^immortalwrt-[0-9]+\.[0-9]+\.[0-9]+-(r[1-9][0-9]*(\.[1-9][0-9]*)?)-6\.18\.[0-9]+-flippy-[0-9]+\+o?$ ]]
[[ ${BASH_REMATCH[1]} == "$revision" ]]
grep -Fx "Project commit: $sha" firmware/image-audit.txt
digest=$(sha256sum "firmware/release/$tag.img.gz" | cut -d' ' -f1)
[[ "$digest" == "$(cat firmware/candidate-sha256.txt)" ]] || fail '测试包校验失败。'
kind=大版本更新
if [[ $revision == *.* ]]; then kind=小版本更新; fi
{
    echo "BUILD_SHA=$sha"
    echo "BUILD_RUN_ID=$run"
    echo "FIRMWARE_ARTIFACT=n1-firmware-$run-$attempt"
    echo "RELEASE_TAG=$tag"
    echo "UPDATE_TYPE=$kind"
} >> "$GITHUB_ENV"
