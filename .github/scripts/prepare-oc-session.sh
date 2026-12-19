#!/usr/bin/env bash
set -euo pipefail
repo="$(printenv GITHUB_REPOSITORY || true)"
target="$(printenv TARGET_NUMBER || printf 0)"
base="$(printenv BASE_REF || printf main)"
state_file="${OC_SESSION_STATE_FILE:-${RUNNER_TEMP:-/tmp}/oc-session-state.json}"
[[ "$target" =~ ^[0-9]+$ && "$target" != 0 ]] || exit 0
emit_env(){ printf '%s=%s\n' "$1" "$2" >> "${GITHUB_ENV:-/dev/null}"; }
emit_out(){ printf '%s=%s\n' "$1" "$2" >> "${GITHUB_OUTPUT:-/dev/null}"; }

branch="$(jq -r '.active_branch // ""' "$state_file" 2>/dev/null || true)"
pr_number="$(jq -r '.active_pr_number // 0' "$state_file" 2>/dev/null || printf 0)"
[[ "$pr_number" =~ ^[0-9]+$ ]] || pr_number=0

# Backward-compatible rescue for a pre-durable-session OpenCode PR.
if [[ -z "$branch" ]]; then
  legacy="$(gh pr list --repo "$repo" --base "$base" --state open --limit 100 --json number,headRefName,createdAt 2>/dev/null |
    jq -r --arg p "opencode/issue$target-" '[.[]|select((.headRefName|startswith($p)))]|sort_by(.createdAt)|last // empty' 2>/dev/null || true)"
  if [[ -n "$legacy" ]]; then
    branch="$(jq -r '.headRefName // ""' <<<"$legacy")"
    pr_number="$(jq -r '.number // 0' <<<"$legacy")"
  else
    branch="oc/session-$target"
  fi
fi

# Resolve the remote explicitly. A network failure must never look like a new thread.
git check-ref-format "refs/heads/$base" >/dev/null
git check-ref-format "refs/heads/$branch" >/dev/null
[[ "$branch" != "$base" && "$branch" != main && "$branch" != -* ]] || exit 1
gh auth setup-git >/dev/null 2>&1 || echo "::warning::Git credential helper unavailable"
fetch_ref() {
  local ref="$1" retry
  for retry in 1 2 3; do
    if git fetch --no-tags origin "+refs/heads/$ref:refs/remotes/origin/$ref"; then return 0; fi
    sleep "$retry"
  done
  echo "::error::Unable to fetch $ref after three attempts" >&2
  return 1
}
remote="$(git ls-remote --heads origin "refs/heads/$branch")"
if [[ -n "$remote" ]]; then
  fetch_ref "$branch"
  git branch "$branch" "origin/$branch"
else
  fetch_ref "$base"
  git branch "$branch" "origin/$base"
fi
previous="$(jq -r '.active_head_sha // empty' "$state_file")"
if [[ -n "$previous" && "$previous" != "$(git rev-parse "$branch")" ]]; then
  echo "::warning::Previously recorded HEAD differs from the resolved branch. Reconcile with live Git before continuing."
fi

head_sha="$(git rev-parse "$branch")"
session_id="$(jq -r --arg target "$target" '.session_id // ("oc-" + $target)' "$state_file" 2>/dev/null || printf 'oc-%s' "$target")"
resume="false"
if [[ "$(jq -r '.state_revision // 0' "$state_file" 2>/dev/null || printf 0)" =~ ^[1-9][0-9]*$ ]]; then resume="true"; fi
now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

json="$(jq --arg branch "$branch" --arg base "$base" --arg head "$head_sha" --arg now "$now" --argjson pr "$pr_number" \
  '.previous_phase=.phase | .previous_status=.status | .previous_head_sha=.active_head_sha | .active_branch=$branch | .base_ref=$base | .active_head_sha=$head | .active_pr_number=$pr | .status="active" |
   .phase=(if .phase=="received" then "branch_ready" else "resuming" end) |
   .state_revision=((.state_revision//0)+1) | .updated_at=$now |
   .next_action=(.next_action // "inspect current durable branch") |
   del(.goal,.capabilities,
       .completed_steps,.remaining_steps,.tests_run,.ci_runs,.research_sources,.warnings,.artifacts,
       .native_session_archive_branch,.native_session_archive_path,.native_session_archive_commit,
       .last_run_id,.agent_attempt,.last_checkpoint_at)' "$state_file")"
printf '%s\n' "$json" > "$state_file"

emit_env OC_SESSION_ID "$session_id"
emit_env OC_SESSION_BRANCH "$branch"
emit_env OC_SESSION_BASE "$base"
emit_env OC_SESSION_START_SHA "$head_sha"
emit_env OC_SESSION_HEAD_SHA "$head_sha"
emit_env OC_SESSION_STATE_FILE "$state_file"
phase="$(jq -r .phase <<<"$json")"
status="$(jq -r .status <<<"$json")"
emit_env OC_SESSION_PHASE "$phase"
emit_env OC_SESSION_STATUS "$status"
emit_env OC_SESSION_RESUME "$resume"
emit_out branch "$branch"
emit_out head_sha "$head_sha"
emit_out resume "$resume"
echo "Durable task branch: $branch @ $head_sha (resume=$resume)"
