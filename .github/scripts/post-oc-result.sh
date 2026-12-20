#!/usr/bin/env bash
set -euo pipefail

repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is required}"
target=0
if [[ -n "${GITHUB_EVENT_PATH:-}" && -f "$GITHUB_EVENT_PATH" ]]; then
  target="$(jq -r '.issue.number // .pull_request.number // 0' "$GITHUB_EVENT_PATH" 2>/dev/null || printf '0')"
fi
[[ "$target" =~ ^[0-9]+$ && "$target" != "0" ]] || exit 0

run_id="${GITHUB_RUN_ID:-0}"
marker="<!-- oc-controller-result:run-$run_id attempt-${GITHUB_RUN_ATTEMPT:-1} -->"
runner_temp="${RUNNER_TEMP:-/tmp}"
result="${RESULT_STATE:-failed}"
reason="${TERMINATION_REASON:-setup_failed}"
checkpoint="${OC_VERIFIED_CHECKPOINT:-}"
head="${ATTEMPT_HEAD:-${OC_SESSION_START_SHA:-}}"
export OC_HANDOFF_FILE="$runner_temp/oc-handoff.md"
sanitize_response() {
  local file="$1"
  sed -E \
    -e '/^\[OPENCODE\]/d' \
    -e '/\[object Object\]/d' \
    -e 's/OC-STATUS:[[:space:]]*//g' \
    -e 's/OC-PLAN:[[:space:]]*//g' \
    -e 's/^OC-DONE:[[:space:]]*//g' \
    -e '/^[[:space:]]*Thinking:[[:space:]]*/d' \
    -e '/^[[:space:]]*⚙[[:space:]]*/d' \
    -e '/^[[:space:]]*\\$[[:space:]]+/d' \
    -e 's/(gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})/[REDACTED_GITHUB_TOKEN]/g' \
    -e 's/(nvapi-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,}|opencode_[A-Za-z0-9_-]{20,}|comp_[A-Za-z0-9_-]{20,})/[REDACTED_API_KEY]/g' \
    -e 's/(Bearer[[:space:]]+)[^[:space:]]+/\1[REDACTED]/g' \
    "$file" | tr -d '\r' | sed 's/[[:space:]]*$//' | python3 -c 'import sys; s=sys.stdin.buffer.read().decode("utf-8", "replace"); limit=52000; sys.stdout.write(s if len(s)<=limit else s[:limit-50]+"\n\n[Response truncated to fit the GitHub comment limit.]\n")'
}

response_file="$runner_temp/opencode-final-response-1.md"
question_file="$runner_temp/oc-clarification.md"
answer=""
if [[ "${OC_RESTORE_FAILED:-false}" == true || "$reason" == import_failed ]]; then
  result=failed
  reason=restore_failed
elif [[ "${OC_PUBLIC_READY:-true}" != true ]]; then
  result=failed
  reason=public_artifact_failed
elif [[ "${A1:-}" == success && "$result" == completed && "$reason" == completed && -s "$response_file" ]]; then
  answer="$(sanitize_response "$response_file")"
  if [[ -n "$answer" ]]; then
    printf 'captured=true\n' >> "$GITHUB_OUTPUT"
  else
    result=failed
    reason=missing_final_answer
  fi
elif [[ "${A1:-}" == clarification && "$result" == awaiting-input && -s "$question_file" ]]; then
  answer="$(sanitize_response "$question_file")"
elif [[ "$reason" == timeout || "$reason" == memory_pressure ]]; then
  result=checkpointed
else
  result=failed
fi

memory_note=""
saved=""
if [[ "$result" == completed && -n "${OC_DEFAULT_BRANCH:-}" && -f .opencode/memory.md ]]; then
  memory_url="$GITHUB_SERVER_URL/$repo/blob/$OC_DEFAULT_BRANCH/.opencode/memory.md"
  if saved="$(node .github/scripts/oc-memory.mjs)"; then
    if [[ "$saved" == saved ]]; then
      memory_note="Updated and verified the [shared profile]($memory_url)."
    elif [[ "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ ]]; then
      memory_note="The [shared profile]($memory_url) was unchanged."
    fi
  else
    memory_note="Shared profile update unverified. Check the [latest version]($memory_url) before retrying."
    echo "::warning::Shared memory update could not be verified."
    if [[ "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ ]]; then
      result=failed
      reason=profile_update_failed
    fi
  fi
fi

next="inspect the error, reconcile the last saved work and await the next owner request"
status=failed
phase=failed
case "$result" in
  completed)
    phase=completed
    status=complete
    next="await the next owner request"
    title="Result" ;;
  awaiting-input)
    phase=waiting_for_clarification
    status=waiting
    next="reply with /oc and your decision"
    title="Clarification required"
    answer="$answer"$'\n\n'"Please $next." ;;
  checkpointed)
    status=active
    phase=checkpointed
    title="Stopped before completion"
    next="check the saved state and await the next owner request"
    answer="The run stopped ($reason). Reply with /oc and the next instruction." ;;
  *)
    title="Run failed"
    case "$reason" in
      restore_failed)
        answer="Could not verify or import the saved conversation. Your request was not run. The saved session is intact." ;;
      gateway_no_response)
        answer="The provider gateway returned HTTP 504. No model output arrived. The previous recovery link was kept. Retry the request once the provider is responsive." ;;
      gateway_timeout)
        answer="The model started work, then the provider gateway returned HTTP 504. Check the recovery point below and reply with /oc and the next instruction." ;;
      provider_no_response)
        answer="OpenCode exhausted its retries waiting for response headers. No model output arrived. The previous recovery link was kept. Retry the request when the provider is responsive." ;;
      provider_header_timeout)
        answer="The model started work, then a later request timed out waiting for response headers. Check the recovery point below and reply with /oc and the next instruction." ;;
      *) answer="The run did not complete ($reason). Check the linked log and reply with /oc and the next instruction to resume." ;;
    esac ;;
esac

if [[ "$phase" == completed && ( "${OC_UPLOAD_VERIFIED:-true}" != true || "${OC_DELIVERY_READY:-true}" != true ) ]]; then
  phase=failed
  status=failed
  title="Response captured · recovery incomplete"
  reason=storage_failed
  answer+=$'\n\nThe controller could not verify all recovery files. Check the last saved checkpoint before retrying.'
fi
if [[ -n "$memory_note" ]]; then
  answer+=$'\n\n'"$memory_note"
fi
if [[ -n "$checkpoint" ]]; then
  answer+=$'\n\n'"Verified checkpoint on ${OC_SESSION_BRANCH:-session branch} · [$checkpoint]($GITHUB_SERVER_URL/$repo/commit/$checkpoint)"
elif [[ "$result" != completed && -n "$head" && "$head" != "${OC_SESSION_START_SHA:-}" ]]; then
  answer+=$'\n\n'"No new controller checkpoint was verified on the remote."
fi
if [[ "$result" != completed && -s "$OC_HANDOFF_FILE" ]]; then
  note="$(sanitize_response "$OC_HANDOFF_FILE")"
  answer+=$'\n\n'"${note:0:3000}"
fi
# Use the staged file count and GitHub's returned artifact ID. A run
# record by itself is not a downloadable delivery.
footer="[Run log]($GITHUB_SERVER_URL/$repo/actions/runs/$run_id)"
if [[ "${OC_PUBLIC_READY:-false}" == true && "${OC_PUBLIC_ARTIFACT_ID:-}" =~ ^[0-9]+$ ]]; then
  count="$(jq -r '.deliverables' "$runner_temp/oc-public/run.json")"
  omitted="$(jq -r '.omitted // 0' "$runner_temp/oc-public/run.json")"
  if [[ "$omitted" =~ ^[1-9][0-9]*$ ]]; then
    footer+=" · Omitted $omitted file(s) containing a runner token"
  fi
  if [[ "$count" =~ ^[1-9][0-9]*$ ]]; then
    label="$count files"
    if [[ "$count" == 1 ]]; then label="1 file"; fi
    footer+=" · [Download $label]($GITHUB_SERVER_URL/$repo/actions/runs/$run_id/artifacts/$OC_PUBLIC_ARTIFACT_ID)"
  elif [[ "$count" == 0 ]]; then
    footer+=" · 0 generated files"
  fi
fi
body="$(printf '%s\n## /oc · %s\n\n%s\n\n%s' "$marker" "$title" "$answer" "$footer")"
publish() {
  local published id
  published="$(gh api --paginate --slurp "/repos/$repo/issues/$target/comments?per_page=100")" || return 1
  id="$(jq -r --arg marker "$marker" 'add // [] | map(select(.user.login == "github-actions[bot]" and (.body | startswith($marker)))) | last.id // empty' <<<"$published")" || return 1
  if [[ "$id" =~ ^[0-9]+$ ]]; then
    published="$(gh api --method PATCH -f "body=$body" "/repos/$repo/issues/comments/$id")" || return 1
  else
    published="$(gh api --method POST -f "body=$body" "/repos/$repo/issues/$target/comments")" || return 1
  fi
  jq -e --arg body "$body" '(.id|type=="number") and .user.login=="github-actions[bot]" and .body==$body' >/dev/null <<<"$published"
}
if publish; then
  printf 'published=true\n' >> "$GITHUB_OUTPUT"
else
  echo "::error::Unable to verify the published response."
  phase=failed
  status=failed
  reason=publication_failed
  next="recover the response and publish it"
fi
printf 'phase=%s\n' "$phase" >> "$GITHUB_OUTPUT"
if [[ "$reason" == restore_failed ]]; then exit 1; fi
if [[ -s "${OC_SESSION_STATE_FILE:-}" && -n "${OC_SESSION_START_SHA:-}" ]]; then
  OC_SESSION_PHASE="$phase" OC_SESSION_STATUS="$status" OC_SESSION_HEAD_SHA="$head" \
    OC_SESSION_MILESTONE=finished OC_TERMINATION_REASON="$reason" OC_SESSION_NEXT_ACTION="$next" \
    bash .github/scripts/record-oc-session-progress.sh
else
  exit 1
fi
