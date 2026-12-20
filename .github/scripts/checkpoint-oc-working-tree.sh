#!/usr/bin/env bash
set -euo pipefail
dir="${1:-.}"
branch="${OC_SESSION_BRANCH:-}"
# shellcheck source=.github/scripts/oc-publish-lib.sh
source "$(cd "$(dirname "$0")" && pwd)/oc-publish-lib.sh"
[[ -n "$branch" && "$branch" != main && "$branch" != "${BASE_REF:-main}" ]] || exit 0
[[ "$(git -C "$dir" branch --show-current)" == "$branch" ]] || {
  echo "::warning::Worktree changed branch. Skipping automatic publication to the original branch."
  exit 1
}
rm -f "$RUNNER_TEMP/oc-invalid-package"
if [[ -n "$(git -C "$dir" status --porcelain)" ]]; then
  oc_guard_repo_publication "$dir" || exit 1
  if ! git -C "$dir" diff --cached --quiet; then
    git -C "$dir" diff --cached --check >/dev/null || echo "::warning::Checkpoint contains whitespace warnings."
    oc_repo_identity "$dir"
    git -C "$dir" commit -m "checkpoint(oc): preserve session progress (run ${GITHUB_RUN_ID:-local})" >/dev/null
  fi
fi
# Also publish clean, local commits. Only a matching remote SHA is durable.
sha="$(git -C "$dir" rev-parse HEAD)"
[[ -n "${OC_SESSION_START_SHA:-}" && "$sha" != "$OC_SESSION_START_SHA" ]] || exit 0
cd "$dir"
remote_head() { oc_git_authed ls-remote --heads origin "refs/heads/$branch" | cut -f1; }
if [[ "$(remote_head)" != "$sha" ]]; then
  oc_git_push origin "HEAD:refs/heads/$branch" >/dev/null || {
    echo "::warning::Checkpoint push failed. Retaining local work for a retry."
    exit 1
  }
  [[ "$(remote_head)" == "$sha" ]] || { echo "::error::Remote SHA mismatch"; exit 1; }
  echo "Durable checkpoint pushed: $branch @ $sha"
fi
printf '%s\n' "$sha" > "$RUNNER_TEMP/oc-verified-checkpoint"
