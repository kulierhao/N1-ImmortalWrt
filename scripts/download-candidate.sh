#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

fail() { echo "$1" >&2; exit 1; }
[[ "$CANDIDATE" =~ ^r[1-9][0-9]*(\.[1-9][0-9]*)?$ ]] || fail '测试包编号无效。'
name="N1-ImmortalWrt-$CANDIDATE-test"
api="repos/$GH_REPO/actions"
# Locate the registered build first. Failed runs may have uploaded a namesake.
git_api="repos/$GH_REPO/git"
gh api "$git_api/matching-refs/tags/immortalwrt-" --paginate | jq -s . > refs.json
object=$(jq -er --arg rev "-$CANDIDATE-6.18." '
    [ .[][] | select(.ref | contains($rev)) | .object.sha ] |
    if length == 1 then first else error("找不到唯一的构建标签。") end
' refs.json)
[[ $object =~ ^[0-9a-f]{40}$ ]]
gh api "$git_api/tags/$object" > tag.json
run=$(jq -er '.message | split("\n")[1] | capture("^Workflow run: (?<id>[1-9][0-9]*)$").id' tag.json)
[[ $run =~ ^[1-9][0-9]*$ ]]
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
attempt=$(jq -r .run_attempt run.json)
[[ $attempt =~ ^[1-9][0-9]*$ ]]
gh run download "$run" --name "$name" --dir firmware
tag=$(cat firmware/candidate.txt)
[[ $tag =~ ^immortalwrt-[0-9]+\.[0-9]+\.[0-9]+-(r[1-9][0-9]*(\.[1-9][0-9]*)?)-6\.18\.[0-9]+-flippy-[0-9]+\+o?$ ]]
[[ ${BASH_REMATCH[1]} == "$CANDIDATE" ]]
grep -Fx "Project commit: $sha" firmware/image-audit.txt
digest=$(sha256sum "firmware/release/$tag.img.gz" | cut -d' ' -f1)
jq -e --arg tag "$tag" --arg sha "$sha" --arg run "$run" --arg digest "$digest" '
    .tag == $tag and .object.type == "commit" and .object.sha == $sha and
    (.message | split("\n") | .[1:4] == ["Workflow run: " + $run, "Source: " + $sha, "SHA256: " + $digest])
' tag.json >/dev/null || fail '构建标签与原测试包不一致。'
kind=大版本更新
if [[ $CANDIDATE == *.* ]]; then kind=小版本更新; fi
{
    echo "BUILD_SHA=$sha"
    echo "BUILD_RUN_ID=$run"
    echo "FIRMWARE_ARTIFACT=n1-firmware-$run-$attempt"
    echo "RELEASE_TAG=$tag"
    echo "UPDATE_TYPE=$kind"
} >> "$GITHUB_ENV"
