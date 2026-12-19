#!/usr/bin/env bash
# Prints only the local path. Can also be called on demand from a fresh session.
set -euo pipefail
umask 077
dir="$(cd "$(dirname "$0")" && pwd)"
artifact="${OC_NATIVE_SESSION_ARTIFACT:-}"
sid="${OC_NATIVE_SESSION_ID:-}"
[[ "$sid" =~ ^ses_[a-zA-Z0-9_-]+$ && "${OC_NATIVE_SESSION_RUN_ID:-}" =~ ^[1-9][0-9]*$ ]]
prefix="opencode-native-session-$TARGET_NUMBER-$sid"
[[ "$artifact" == "$prefix" || "$artifact" == "$prefix-sealed-"[0-9]* ]] || exit 1
dest="$(mktemp -d "$RUNNER_TEMP/oc-restore.XXXXXXXX")"
if ! timeout 120s gh run download "$OC_NATIVE_SESSION_RUN_ID" -R "$GITHUB_REPOSITORY" -n "$artifact" -D "$dest/input" >&2; then
  [[ "$artifact" == "$prefix" ]] || exit 1
  python3 "$dir/oc-vault.py" lookup "$dest/session.ocenc"
  node "$dir/oc-archive.mjs" open "$dest/session.ocenc" "$dest/session.json"
elif [[ "$artifact" == "$prefix" ]]; then
  # Existing plaintext archives are read only for backwards compatibility.
  legacy="$(find "$dest/input" -type f -name '*.json' -print -quit)"
  node "$dir/oc-archive.mjs" legacy "$legacy" "$dest/session.json"
else
  node "$dir/oc-archive.mjs" open "$dest/input/session.ocenc" "$dest/session.json"
fi
printf '%s\n' "$dest/session.json"
