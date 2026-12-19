#!/usr/bin/env bash
set -euo pipefail

state="${OC_SESSION_STATE_FILE:-${RUNNER_TEMP:-/tmp}/oc-session-state.json}"
[[ -s "$state" ]] || exit 1
request="${OC_REQUEST_FILE:-/dev/null}"
handoff="${OC_HANDOFF_FILE:-/dev/null}"
[[ -s "$request" ]] || request=/dev/null
[[ -s "$handoff" ]] || handoff=/dev/null
head="${OC_SESSION_HEAD_SHA:-}"
checkpoint="${OC_VERIFIED_CHECKPOINT:-}"
json="$(jq -c --arg head "$head" --arg checkpoint "$checkpoint" \
    --rawfile request "$request" --rawfile handoff "$handoff" '
    .phase = (env.OC_SESSION_PHASE // .phase)
    | .status = (env.OC_SESSION_STATUS // .status)
    | .milestone = (env.OC_SESSION_MILESTONE // .milestone)
    | .trigger_id = env.OC_TRIGGER_ID
    | if .milestone == "finished" then .last_processed_comment_id = (env.OC_TRIGGER_ID // .last_processed_comment_id) else . end
    | .next_action = (env.OC_SESSION_NEXT_ACTION // .next_action)
    | .last_run_id = env.GITHUB_RUN_ID
    | .current_request = (if $request != ""
        then $request[:1500] else (.current_request // "") end)
    | .handoff = (if $handoff != "" then $handoff[:3000] else (.handoff // "") end)
    | .active_branch = (env.OC_SESSION_BRANCH // .active_branch)
    | .active_head_sha = (if $head != "" then $head else .active_head_sha end)
    | .target_branch = (env.OC_TARGET_BRANCH // (if (.target_repository // "") == "" then .active_branch else .target_branch end))
    | .remote_checkpoint_sha = (if $checkpoint != "" then $checkpoint else .remote_checkpoint_sha end)
    | .durable_work = (env.OC_DURABLE_WORK == "true")
    | .termination_reason = (env.OC_TERMINATION_REASON // .termination_reason)
    | if env.OC_UPLOAD_VERIFIED == "true" then
        .native_session_id = env.OC_NATIVE_SESSION_ID
        | .native_session_run_id = (env.GITHUB_RUN_ID | tonumber)
        | .native_session_artifact = env.OC_NATIVE_SESSION_ARTIFACT
        | .native_session_exported = true
      else . end
    | .updated_at = (now | todateiso8601)
    | .state_revision = ((.state_revision // 0) + 1)
  ' "$state")"
if SESSION_JSON="$json" bash "$(dirname "$0")/oc-session-state.sh" set; then
  printf 'memory_persisted=true\n' >> "${GITHUB_OUTPUT:-/dev/null}"
  echo "Session checkpoint: phase=$(jq -r .phase "$state") revision=$(jq -r .state_revision "$state")"
else
  printf 'memory_persisted=false\n' >> "${GITHUB_OUTPUT:-/dev/null}"
  echo "::error::Session revision could not be persisted."
  exit 1
fi
