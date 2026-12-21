#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

fail() { echo "$1" >&2; exit 1; }
[[ "$CANDIDATE" =~ ^r[1-9][0-9]*(\.[1-9][0-9]*)?$ ]] || fail '请填写固件编号，例如 r26 或 r26.1。'
revision=$CANDIDATE
prefix="N1-ImmortalWrt-$revision"
api="repos/$GH_REPO/actions"

# Order by upload time, including reruns of older workflows. Match the
# previous naming scheme only when the embedded run ID is genuine.
gh api "$api/artifacts?per_page=100" --paginate > artifacts.json
jq -sr --arg prefix "$prefix" '
    [.[].artifacts[] | select(.workflow_run.head_branch == "main")
     | select(.name == ($prefix + "-test") or
         ((.name | startswith($prefix)) and
          (.name | ltrimstr($prefix) | test("^-[1-9][0-9]*-[1-9][0-9]*-test$"))))
    ] | sort_by(.created_at,.id) | reverse[]
      | [.workflow_run.id,.name,.expired] | @tsv
' artifacts.json > candidates.tsv
found=false
while IFS=$'\t' read -r run name expired; do
    [[ $run =~ ^[1-9][0-9]*$ ]] || fail '构建记录无效。'
    gh api "$api/runs/$run" > run.json
    jq -e --arg repo "$GH_REPO" --argjson id "$run" '
        .id == $id and .path == ".github/workflows/build.yml" and
        .event == "workflow_dispatch" and .head_branch == "main" and
        .head_repository.full_name == $repo and .conclusion == "success" and
        (.head_sha | test("^[0-9a-f]{40}$"))
    ' run.json >/dev/null || continue
    [[ $expired == false ]] || fail '最新测试包已过期，请重新构建并验收。'
    attempt=$(jq -r .run_attempt run.json)
    [[ $attempt =~ ^[1-9][0-9]*$ ]] || fail '构建记录无效。'
    sha=$(jq -r .head_sha run.json)
    found=true
    break
done < candidates.tsv
[[ $found == true ]] || fail '未找到该编号成功构建的测试包。'
echo "下载已通过检查的测试包 https://github.com/$GH_REPO/actions/runs/$run"
gh run download "$run" --name "$name" --dir firmware
if [[ $name == "$prefix-test" ]]; then
    [[ $(cat firmware/candidate-run.txt) == "$run-$attempt" ]] || fail '测试包与构建记录不匹配。'
else
    [[ $name == "$prefix-$run-$attempt-test" ]] || fail '该构建已重新运行，请重新验收测试包。'
fi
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
