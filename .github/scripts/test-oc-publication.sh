#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=.github/scripts/oc-publish-lib.sh
source .github/scripts/oc-publish-lib.sh
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export RUNNER_TEMP="$tmp" OC_GENERATED_ARTIFACT_DIR="$tmp/oc-generated"
export GH_TOKEN="fixture-only-unique-token-value"
repo="$tmp/repo"
git init -q "$repo"
git -C "$repo" -c user.name=Tester -c user.email=test@example.org commit --allow-empty -qm base
printf '%s\n' '-----BEGIN RSA PRIVATE KEY-----' 'opencode_example_identifier_for_tests' > "$repo/labels"
printf '%s' "$GH_TOKEN" > "$repo/token [1]"
printf 'unchanged' > "$repo/ordinary"
mkdir -p "$OC_GENERATED_ARTIFACT_DIR"
cp "$repo/labels" "$OC_GENERATED_ARTIFACT_DIR/labels"
{ head -c 65530 /dev/zero; printf '%s' "$GH_TOKEN"; } > "$OC_GENERATED_ARTIFACT_DIR/omitted"
{ head -c 2048 /dev/zero; cat "$repo/labels"; } > "$repo/library.apk"
OC_CHECKPOINT_MAX_FILE_BYTES=1024 oc_guard_repo_publication "$repo"
[[ "$(git -C "$repo" diff --cached --name-only)" == $'labels\nordinary' ]]
[[ -s "$repo/token [1]" ]]
node .github/scripts/oc-deliverables.mjs
cmp "$repo/labels" "$tmp/oc-public/deliverables/labels"
cmp "$repo/library.apk" "$tmp/oc-public/deliverables/files/library.apk"
[[ ! -e "$tmp/oc-public/deliverables/omitted" ]]
jq -e '.deliverables==2 and .omitted==1 and .delivery_digest!=null' "$tmp/oc-public/run.json"
rm "$repo/token [1]"
oc_guard_repo_publication "$repo"
