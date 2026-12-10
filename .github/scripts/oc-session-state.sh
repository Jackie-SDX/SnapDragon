#!/usr/bin/env bash
set -euo pipefail

repo="$(printenv GITHUB_REPOSITORY || true)"
target="$(printenv TARGET_NUMBER || printf 0)"
cmd="$1"
runner_temp="$(printenv RUNNER_TEMP || printf /tmp)"
state_file="$(printenv OC_SESSION_STATE_FILE || printf '%s/oc-session-state.json' "$runner_temp")"
state_marker="<!-- oc-session-state:v2 issue:$target -->"
state_end="<!-- /oc-session-state -->"
memory_marker="<!-- oc-session-memory:v2 issue:$target -->"
memory_end="<!-- /oc-session-memory -->"
legacy_marker="<!-- oc-session-state:v1 issue:$target -->"

mkdir -p "$runner_temp"
[[ "$target" =~ ^[0-9]+$ && "$target" != 0 && -n "$repo" ]] || exit 0
env_file="$(printenv GITHUB_ENV || printf /dev/null)"
out_file="$(printenv GITHUB_OUTPUT || printf /dev/null)"
emit_env(){ printf '%s=%s\n' "$1" "$2" >> "$env_file"; }
emit_out(){ printf '%s=%s\n' "$1" "$2" >> "$out_file"; }

issue_body(){ gh issue view "$target" --repo "$repo" --json body --jq .body 2>/dev/null || gh api "/repos/$repo/issues/$target" --jq .body 2>/dev/null; }
comments_json(){ gh api --paginate --slurp "/repos/$repo/issues/$target/comments?per_page=100" 2>/dev/null | jq -c 'add // []'; }
extract_block(){
  local body="$1" begin="$2" end="$3"
  awk -v a="$begin" -v b="$end" 'index($0,a){inside=1;next} index($0,b){inside=0;next} inside{print}' <<<"$body"
}
legacy_comment_id(){
  comments_json | jq -r --arg marker "$legacy_marker" '[.[] | select(.user.login == "github-actions[bot]") | select((.body // "") | contains($marker)) | .id] | last // empty'
}
remove_legacy_comment(){
  local id
  id="$(legacy_comment_id || true)"
  [[ "$id" =~ ^[0-9]+$ ]] || return 0
  gh api --method DELETE "/repos/$repo/issues/comments/$id" >/dev/null 2>&1 || true
}
normalize_state(){
  jq -c '
    .current_request = (.current_request // .goal // "")
    | del(.goal,.milestone,.capabilities,.last_verified_evidence,.last_processed_comment_id,
          .completed_steps,.remaining_steps,.tests_run,.ci_runs,.research_sources,.warnings,.artifacts,
          .native_session_archive_branch,.native_session_archive_path,.native_session_archive_commit,
          .last_run_id,.agent_attempt,.last_checkpoint_at)
  ' <<<"$1"
}
write_memory(){
  local json comments id body response expected_sid expected_revision
  json="$(normalize_state "$(cat "$state_file")")"
  printf '%s\n' "$json" > "$state_file"
  comments="$(comments_json)" || return 1
  id="$(jq -r --arg marker "$state_marker" '[.[] | select(.user.login == "github-actions[bot]") | select((.body // "") | contains($marker)) | .id] | last // empty' <<<"$comments")"
  body="$(jq -nr --arg marker "$state_marker" --arg json "$json" --arg closing "$state_end" '$marker+"\nSTATE-BEGIN\n"+$json+"\nSTATE-END\n"+$closing')"
  if [[ "$id" =~ ^[0-9]+$ ]]; then
    response="$(gh api --method PATCH -f "body=$body" "/repos/$repo/issues/comments/$id")" || return 1
  else
    response="$(gh api --method POST -f "body=$body" "/repos/$repo/issues/$target/comments")" || return 1
  fi
  expected_sid="$(jq -r '.session_id // ""' "$state_file")"
  expected_revision="$(jq -r '.state_revision // 0' "$state_file")"
  jq -e --arg body "$body" --arg sid "$expected_sid" --argjson rev "$expected_revision" '
    .body == $body and .user.login == "github-actions[bot]" and
    (.id | type == "number") and
    ((.body | split("\n")) as $lines
      | ($lines | index("STATE-BEGIN")) as $start
      | ($lines | index("STATE-END")) as $finish
      | ($lines[($start + 1):$finish] | join("\n") | fromjson)
      | .session_id == $sid and (.state_revision // 0) == $rev)
  ' >/dev/null 2>&1 <<<"$response" || return 1
  remove_legacy_comment || true
}
export_state(){
  local json="$1"
  printf '%s\n' "$json" > "$state_file"
  emit_env OC_SESSION_STATE_FILE "$state_file"
  emit_env OC_SESSION_ID "$(jq -r '.session_id // ""' "$state_file")"
  emit_env OC_SESSION_BRANCH "$(jq -r '.active_branch // ""' "$state_file")"
  emit_env OC_SESSION_BASE "$(jq -r '.base_ref // "main"' "$state_file")"
  emit_env OC_SESSION_HEAD_SHA "$(jq -r '.active_head_sha // ""' "$state_file")"
  emit_env OC_SESSION_PR_NUMBER "$(jq -r '.active_pr_number // 0' "$state_file")"
  emit_env OC_SESSION_PR_URL "$(jq -r '.active_pr_url // ""' "$state_file")"
  emit_env OC_SESSION_PHASE "$(jq -r '.phase // "unknown"' "$state_file")"
  emit_env OC_SESSION_STATUS "$(jq -r '.status // "new"' "$state_file")"
  emit_env OC_NATIVE_SESSION_ID "$(jq -r '.native_session_id // ""' "$state_file")"
  emit_env OC_NATIVE_SESSION_RUN_ID "$(jq -r '.native_session_run_id // ""' "$state_file")"
  emit_env OC_NATIVE_SESSION_ARTIFACT "$(jq -r '.native_session_artifact // ""' "$state_file")"
  emit_env OC_NATIVE_SESSION_EXPORTED "$(jq -r '.native_session_exported // false' "$state_file")"
  emit_env OC_SESSION_EXISTS true
  emit_out state_file "$state_file"
  emit_out session_id "$(jq -r '.session_id // ""' "$state_file")"
  emit_out branch "$(jq -r '.active_branch // ""' "$state_file")"
  emit_out head_sha "$(jq -r '.active_head_sha // ""' "$state_file")"
  emit_out pr_number "$(jq -r '.active_pr_number // 0' "$state_file")"
  emit_out pr_url "$(jq -r '.active_pr_url // ""' "$state_file")"
  emit_out phase "$(jq -r '.phase // "unknown"' "$state_file")"
}
valid_json(){ [[ -n "$(printf '%s' "$1" | tr -d '[:space:]')" ]] && jq -e 'type=="object"' >/dev/null 2>&1 <<<"$1"; }
valid_candidate(){
  local candidate="$1" expected_target="$2" stored_target
  valid_json "$candidate" || return 1
  jq -e --arg repo "$repo" --argjson issue "$target" '(.repository // "") == $repo and (.issue // -1) == $issue' >/dev/null 2>&1 <<<"$candidate" || return 1
  stored_target="$(jq -r '.target_repository // ""' <<<"$candidate")"
  if [[ -n "$expected_target" || -n "$stored_target" ]] && [[ "$expected_target" != "$stored_target" ]]; then
    echo "::warning title=Session scope mismatch::Ignoring durable memory for $stored_target because this request targets $expected_target."
    return 1
  fi
  return 0
}

case "$cmd" in
  load)
    base="$(printenv BASE_REF || printf main)"
    expected_target="$(printenv OC_TARGET_REPO || true)"
    target_repo="$(printenv OC_TARGET_REPO || true)"
    target_base="$(printenv OC_TARGET_BASE || printf '%s' "$base")"
    target_branch="$(printenv OC_TARGET_BRANCH || true)"
    if [[ "$(printenv OC_NEW_SESSION_REQUEST || printf false)" == true ]]; then
      now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
      fresh_suffix="$(date -u +%Y%m%d%H%M%S)-$(printenv GITHUB_RUN_ID || printf 0)-$(printenv GITHUB_RUN_ATTEMPT || printf 1)"
      fresh_session_id="oc-$target-new-$fresh_suffix"
      fresh_branch="oc/session-$target-new-$fresh_suffix"
      json="$(jq -n --arg repo "$repo" --arg sid "$fresh_session_id" --arg base "$base" --arg target_repo "$target_repo" --arg target_base "$target_base" --arg target_branch "$target_branch" --arg now "$now" --argjson issue "$target" --arg branch "$fresh_branch" '{
        schema_version:2,session_id:$sid,repository:$repo,issue:$issue,base_ref:$base,
        active_branch:$branch,active_pr_number:0,active_pr_url:"",active_head_sha:"",
        phase:"received",status:"new",state_revision:0,current_request:"",next_action:"classify request",
        durable_work:false,target_repository:$target_repo,target_base:$target_base,target_branch:$target_branch,
        last_verified_sha:"",native_session_id:"",native_session_run_id:null,
        native_session_artifact:"",native_session_exported:false,created_at:$now,updated_at:$now
      }')"
      export_state "$json"
      emit_env OC_SESSION_MEMORY_PERSISTED false
      emit_env OC_SESSION_EXISTS false
      echo "Started fresh /oc session $fresh_session_id on $fresh_branch"
      exit 0
    fi

    body="$(issue_body || true)"
    issue_json="$(extract_block "$body" "$memory_marker" "$memory_end" | sed -n '/^STATE-BEGIN$/,/^STATE-END$/p' | sed '1d;$d')"
    source_kind=issue
    candidate="$issue_json"
    if ! valid_candidate "$candidate" "$expected_target"; then
      comments="$(comments_json || printf '[]')"
      candidate="$(jq -r --arg marker "$state_marker" '[.[] | select(.user.login == "github-actions[bot]") | select((.body // "") | contains($marker))] | last | .body // empty' <<<"$comments" | sed -n '/^STATE-BEGIN$/,/^STATE-END$/p' | sed '1d;$d')"
      source_kind=comment
      if ! valid_candidate "$candidate" "$expected_target"; then
        candidate="$(jq -r --arg marker "$legacy_marker" '[.[] | select(.user.login == "github-actions[bot]") | select((.body // "") | contains($marker))] | last | .body // empty' <<<"$comments" | sed -n '/^STATE-BEGIN$/,/^STATE-END$/p' | sed '1d;$d')"
        source_kind=legacy_comment
      fi
    fi
    if valid_candidate "$candidate" "$expected_target"; then
      json="$(normalize_state "$candidate")"
      export_state "$json"
      if [[ "$source_kind" != comment ]]; then
        if write_memory; then
          if [[ "$source_kind" == issue && "$body" == *"$memory_marker"* ]]; then
            stripped="$(awk -v a="$memory_marker" -v b="$memory_end" 'index($0,a){inside=1;next} index($0,b){inside=0;next} !inside{print}' <<<"$body")"
            gh api --method PATCH -f "body=$stripped" "/repos/$repo/issues/$target" >/dev/null || echo "::warning title=Old session state migration incomplete::The bot comment was saved, but hidden issue-body state remains until the next successful save."
          fi
        else
          echo "::warning title=Session state migration incomplete::Continuing with the previously stored durable state."
        fi
      fi
      echo "Loaded durable session memory $(jq -r '.session_id' "$state_file")"
      emit_env OC_SESSION_MEMORY_PERSISTED true
      emit_env OC_SESSION_EXISTS true
      exit 0
    fi

    now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    json="$(jq -n --arg repo "$repo" --arg base "$base" --arg now "$now" --arg sid "oc-$target" --arg target_base "$base" --argjson issue "$target" '{
      schema_version:2,session_id:$sid,repository:$repo,issue:$issue,base_ref:$base,
      active_branch:"",active_pr_number:0,active_pr_url:"",active_head_sha:"",
      phase:"received",status:"new",state_revision:0,current_request:"",next_action:"classify request",
      durable_work:false,target_repository:"",target_base:$target_base,target_branch:"",
      last_verified_sha:"",native_session_id:"",native_session_run_id:null,
      native_session_artifact:"",native_session_exported:false,created_at:$now,updated_at:$now
    }')"
    export_state "$json"
    emit_env OC_SESSION_MEMORY_PERSISTED false
    emit_env OC_SESSION_EXISTS false
    ;;
  save|checkpoint|set)
    [[ -f "$state_file" ]] || exit 0
    if [[ "$cmd" == set ]]; then
      json="$(printenv SESSION_JSON || true)"
      valid_json "$json" || exit 2
      printf '%s\n' "$(normalize_state "$json")" > "$state_file"
    fi
    if grep -Eq 'gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-or-v1-[A-Za-z0-9_-]{20,}|opencode_[A-Za-z0-9_-]{20,}|comp_[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{20,}|Bearer[[:space:]]+[A-Za-z0-9._-]+' "$state_file"; then
      echo "::warning title=Session memory blocked::Potential credential material detected."
      exit 0
    fi
    memory_persisted=true
    write_memory || memory_persisted=false
    export_state "$(cat "$state_file")"
    emit_env OC_SESSION_MEMORY_PERSISTED "$memory_persisted"
    [[ "$memory_persisted" == true ]]
    ;;
  *) exit 2 ;;
esac
