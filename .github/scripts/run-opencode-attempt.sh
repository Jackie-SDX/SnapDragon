#!/usr/bin/env bash
set -u
umask 077

attempt="${1:-unknown}"
runner_temp="${RUNNER_TEMP:-/tmp}"
output_file="${GITHUB_OUTPUT:-/dev/null}"
agent_timeout_minutes="$(printenv OPENCODE_AGENT_TIMEOUT_MINUTES || printf 330)"
job_budget_seconds="$(printenv OC_JOB_BUDGET_SECONDS || printf 20700)"
job_safety_seconds="$(printenv OC_JOB_SAFETY_MARGIN_SECONDS || printf 900)"
heartbeat_interval="$(printenv OC_PROGRESS_INTERVAL_SECONDS || printf 60)"
memory_reserve_percent="$(printenv OC_MEMORY_RESERVE_PERCENT || printf 10)"

[[ "$agent_timeout_minutes" =~ ^[0-9]+$ && "$agent_timeout_minutes" -ge 1 && "$agent_timeout_minutes" -lt 360 ]] || {
  echo "::error title=Invalid OpenCode timeout::Expected 1-359 minutes." >&2
  exit 2
}
command -v timeout >/dev/null 2>&1 || { echo "::error title=Missing timeout utility::GNU timeout is required." >&2; exit 2; }
command -v mkfifo >/dev/null 2>&1 || { echo "::error title=Missing mkfifo utility::mkfifo is required." >&2; exit 2; }
[[ "$heartbeat_interval" =~ ^[0-9]+$ && "$heartbeat_interval" -ge 1 ]] || heartbeat_interval=60
[[ "$memory_reserve_percent" =~ ^[0-9]+$ && "$memory_reserve_percent" -ge 10 && "$memory_reserve_percent" -le 70 ]] || memory_reserve_percent=10

safe_log="$runner_temp/opencode-$attempt-safe.log"
progress_log="$runner_temp/opencode-$attempt-progress.log"
fifo="$runner_temp/opencode-$attempt.fifo"
display_fifo="$runner_temp/opencode-$attempt-display.fifo"
final_response_file="$runner_temp/opencode-final-response-$attempt.md"
memory_stop_file="$runner_temp/opencode-$attempt-memory-stop"
memory_report_file="$runner_temp/opencode-$attempt-memory-report.txt"
generated_artifact_dir="${OC_GENERATED_ARTIFACT_DIR:-$runner_temp/oc-generated}"
export OC_GENERATED_ARTIFACT_DIR="$generated_artifact_dir"
native_session_id_file="$runner_temp/opencode-$attempt-native-session-id"
opencode_config_file="$runner_temp/opencode-$attempt-session-config.json"

rm -f "$safe_log" "$progress_log" "$fifo" "$display_fifo" "$final_response_file" "$native_session_id_file" "$memory_stop_file" "$memory_report_file" "$opencode_config_file"
: > "$native_session_id_file"
candidate="$final_response_file.candidate"
rm -f "$candidate" "$candidate.failure" "$runner_temp/oc-verified-checkpoint" "$runner_temp/oc-blocker.md"
export OC_HANDOFF_FILE="$runner_temp/oc-handoff.md"
export OC_CLARIFICATION_FILE="$runner_temp/oc-clarification.md"
export OC_RECOVER_SESSION="$PWD/.github/scripts/recover-oc-session.sh"
rm -f "$OC_HANDOFF_FILE" "$OC_CLARIFICATION_FILE"

controller_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
agent_worktree="$runner_temp/opencode-agent-$$-$attempt"
agent_cwd="$agent_worktree"
session_branch="$(printenv OC_SESSION_BRANCH || true)"
native_session_id=""
prior_session_id="${OC_NATIVE_SESSION_ID:-}"
native_restore_file="$(printenv OC_NATIVE_SESSION_EXPORT_FILE || true)"
native_import_timeout_seconds="$(printenv OPENCODE_NATIVE_IMPORT_TIMEOUT_SECONDS || printf 90)"
if [[ ! "$native_import_timeout_seconds" =~ ^[0-9]+$ ]] || (( native_import_timeout_seconds < 10 || native_import_timeout_seconds > 240 )); then
  echo "::warning title=Invalid native import timeout::Using the safe default of 90 seconds."
  native_import_timeout_seconds=90
fi
# shellcheck source=.github/scripts/oc-native-session-policy.sh
source "$(dirname "${BASH_SOURCE[0]}")/oc-native-session-policy.sh"
native_session_export_file=""
native_session_artifact=""

request="${OC_COMMAND_TEXT:-}"
if [[ -s "${OC_REQUEST_FILE:-}" ]]; then
  request="$(cat "$OC_REQUEST_FILE")"
elif [[ -z "$request" && -s "${GITHUB_EVENT_PATH:-}" ]]; then
  request="$(jq -r '.comment.body // "" | sub("^/(oc|opencode)\\s+";"")' "$GITHUB_EVENT_PATH")"
fi
[[ -n "$request" ]] || request="Execute the user's latest request."
context_file="${OC_ISSUE_CONTEXT_SEED_FILE:-}"
context_block=""
if [[ -s "$context_file" ]]; then
  context_block="$(cat "$context_file")"
elif [[ -s "${OC_SESSION_STATE_FILE:-}" ]]; then
  context_block="$(jq -c '{active_branch,active_head_sha,current_request,previous_phase,next_action,handoff}' "$OC_SESSION_STATE_FILE")"
fi
initial_sha="$(printenv OC_INITIAL_SHA 2>/dev/null || true)"
[[ -n "$initial_sha" ]] || initial_sha="$(printenv INITIAL_SHA 2>/dev/null || true)"
[[ -n "$initial_sha" ]] || initial_sha="$(git rev-parse HEAD)"

# shellcheck disable=SC2317,SC2329
cleanup() {
  if [[ -n "${heartbeat_pid:-}" ]]; then kill "$heartbeat_pid" 2>/dev/null || true; fi
  if [[ -n "${watchdog_pid:-}" ]]; then kill "$watchdog_pid" 2>/dev/null || true; fi
  [[ -n "$agent_worktree" && -d "$agent_worktree" ]] && {
    git -C "$controller_root" worktree remove --force "$agent_worktree" >/dev/null 2>&1 || true
  }
  if [[ -n "${filter_pid:-}" ]]; then kill "$filter_pid" 2>/dev/null || true; fi
  rm -f "$opencode_config_file"
  rm -f "$fifo" "$display_fifo"
}
trap cleanup EXIT

git -C "$controller_root" config extensions.worktreeConfig true >/dev/null 2>&1 || {
  echo "::error title=Agent worktree configuration failed::Could not enable per-worktree Git configuration." >&2
  exit 2
}

if [[ -n "$session_branch" ]] && git -C "$controller_root" show-ref --verify --quiet "refs/heads/$session_branch"; then
  git -C "$controller_root" worktree add "$agent_worktree" "$session_branch" >/dev/null 2>&1 || {
    echo "::error title=Agent worktree setup failed::Could not create the durable session worktree." >&2
    exit 2
  }
else
  git -C "$controller_root" worktree add --detach "$agent_worktree" "$initial_sha" >/dev/null 2>&1 || {
    echo "::error title=Agent worktree setup failed::Could not create an isolated OpenCode worktree." >&2
    exit 2
  }
fi

# Older work branches may lack the SDK ignore file. Track the exact bootstrap
# bytes so setup alone cannot produce a progress commit.
if [[ ! -e "$agent_cwd/.opencode/.gitignore" ]]; then
  export OC_SDK_IGNORE_BASELINE="$runner_temp/oc-sdk-ignore-$attempt"
fi
bash "$controller_root/.github/scripts/preinstall-opencode-deps.sh" "$agent_cwd" || true
if [[ -n "${OC_SDK_IGNORE_BASELINE:-}" && -f "$agent_cwd/.opencode/.gitignore" ]]; then
  cp "$agent_cwd/.opencode/.gitignore" "$OC_SDK_IGNORE_BASELINE" || exit 1
fi

model_name="${MODEL:-opencode/mimo-v2.6-flash-free}"
variant="$(printenv VARIANT || true)"
if [[ -n "$variant" ]]; then
  model_name="${model_name%%#*}#$variant"
fi
opencode_isolated_env=(env -u GITHUB_ENV -u GITHUB_OUTPUT -u GITHUB_PATH -u GITHUB_STEP_SUMMARY -u COMPOSIO_API_KEY -u COMPOSIO_USER_ID -u COMPOSIO_MCP_URL -u COMPOSIO_MCP_HEADERS_JSON "OPENCODE_CONFIG=$opencode_config_file")
agent_cmd=(opencode --standalone run --title "SnapDragon #${TARGET_NUMBER:-local}" --format json --model "$model_name" --agent build --thinking)

restore_native_session() {
  [[ "$prior_session_id" =~ ^ses_[A-Za-z0-9_-]+$ && -s "$native_restore_file" ]] || return 0
  oc_should_restore_native_session "${OC_PREVIOUS_PHASE:-${OC_SESSION_PHASE:-}}" "${OC_PREVIOUS_STATUS:-${OC_SESSION_STATUS:-}}" || return 0
  native_session_id="$prior_session_id"
  printf '%s\n' "$native_session_id" > "$native_session_id_file"
  echo "[OC] restoring active native session (limit=${native_import_timeout_seconds}s)"
  if (cd "$agent_cwd" && timeout --signal=TERM --kill-after=5s "${native_import_timeout_seconds}s" "${opencode_isolated_env[@]}" opencode --standalone session import "$native_restore_file" --directory "$agent_cwd" >/dev/null 2>&1); then
    agent_cmd=(opencode --standalone run --session "$native_session_id" --format json --model "$model_name" --agent build --thinking)
    echo "[OC] native OpenCode session restored"
  else
    import_exit=$?
    if [[ "$import_exit" -eq 124 || "$import_exit" -eq 137 ]]; then
      echo "::warning title=Native OpenCode session import timed out::Import exceeded ${native_import_timeout_seconds}s; continuing from durable branch and issue context."
    else
      echo "::warning title=Native OpenCode session restore failed::opencode import exited with status $import_exit; continuing from durable branch and issue context."
    fi
    native_session_id=""
    native_restore_file=""
    : > "$native_session_id_file"
  fi
}
# OpenCode 2.x supports remote MCP directly. Keep the short-lived session
# headers in a mode-600 runner-temp config instead of starting a local bridge.
mcp_url="${COMPOSIO_MCP_URL:-}"
mcp_headers="$(printenv COMPOSIO_MCP_HEADERS_JSON || printf '{}')"
if [[ -n "$mcp_url" && "$mcp_url" =~ ^https://(app|backend)\.composio\.dev/tool_router/(v[0-9]+/)?[^/]+/mcp$ ]] \
   && jq -e 'type == "object" and all(to_entries[]; (.key | test("^[A-Za-z0-9-]+$")) and (.value | type == "string" and (test("[\\r\\n]") | not)))' >/dev/null 2>&1 <<<"$mcp_headers"; then
  jq -cn --arg url "$mcp_url" --argjson headers "$mcp_headers" '{
    "$schema":"https://opencode.ai/config.json",
    mcp:{composio:{type:"remote",url:$url,oauth:false,headers:$headers,enabled:true,timeout:20000}}
  }' > "$opencode_config_file"
else
  if [[ -n "$mcp_url" ]]; then
    echo "::warning title=Composio MCP configuration rejected::The session endpoint or headers failed validation; OpenCode will continue without Composio tools."
  fi
  jq -cn '{"$schema":"https://opencode.ai/config.json","mcp":{}}' > "$opencode_config_file"
fi
chmod 600 "$opencode_config_file"

# Load the shared profile as a system instruction from this controller revision.
# A worktree can predate the profile by months. Never replay it as a user turn.
export OC_MEMORY_FILE="$runner_temp/oc-memory.md"
if [[ -s "$controller_root/.opencode/memory.md" ]]; then
  cp "$controller_root/.opencode/memory.md" "$OC_MEMORY_FILE" || exit 1
  jq --arg profile "$OC_MEMORY_FILE" '.instructions = [$profile]' "$opencode_config_file" > "$opencode_config_file.tmp" &&
    mv "$opencode_config_file.tmp" "$opencode_config_file" || exit 1
fi
if [[ "$model_name" == nvidia/* ]]; then
  if [[ -z "${NVIDIA_API_KEY:-}" ]]; then
    echo "::error::NVIDIA_API_KEY is missing"
    exit 1
  fi
  # OpenCode defaults to five minutes, then requeues the same request.
  # Give slow NIM queues the longer ten-minute header window. Leave native
  # retries, streaming idle timeout and the absolute job deadline in charge.
  echo "[OC] NVIDIA request header wait: 600s per try. OpenCode owns retry backoff."
  jq '.provider.nvidia = {npm:"@ai-sdk/openai-compatible",name:"NVIDIA NIM",options:{baseURL:"https://integrate.api.nvidia.com/v1",headerTimeout:600000,apiKey:"{env:NVIDIA_API_KEY}"},models:{"moonshotai/kimi-k3.1-pro":{name:"Kimi K3.1 Pro"}}}' "$opencode_config_file" > "$opencode_config_file.tmp"
  cat "$opencode_config_file.tmp" > "$opencode_config_file"
  rm -f "$opencode_config_file.tmp"
fi


# Import after the per-run config exists, so the private server sees the same
# Composio MCP settings as the later agent run.
restore_native_session

configured_timeout_seconds=$((agent_timeout_minutes * 60))
effective_timeout_seconds="$configured_timeout_seconds"
job_start_epoch="$(printenv OC_JOB_START_EPOCH || true)"
if [[ "$job_budget_seconds" =~ ^[0-9]+$ && "$job_safety_seconds" =~ ^[0-9]+$ && "$job_start_epoch" =~ ^[0-9]+$ ]]; then
  elapsed=$(( $(date +%s) - job_start_epoch ))
  remaining=$((job_budget_seconds - elapsed - job_safety_seconds))
  (( remaining < effective_timeout_seconds )) && effective_timeout_seconds="$remaining"
fi
(( effective_timeout_seconds >= 1 )) || {
  printf 'termination_reason=timeout\n' >> "$output_file"
  exit 124
}

start_epoch="$(date +%s)"
export OC_WORK_DEADLINE_EPOCH=$((start_epoch + effective_timeout_seconds))
deadline="$(date -u -d "@$OC_WORK_DEADLINE_EPOCH" +%FT%TZ)"
prompt="$(printf 'Current owner request (mode %s)\n%s\n\nWork deadline %s UTC. Runner is disposable. Checkpoint before the deadline.\n\nHistorical evidence only\n%s' "${OC_REQUEST_MODE:-request}" "$request" "$deadline" "$context_block")"
if [[ "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ ]]; then
  prompt="$(printf 'Shared profile edit only. Update %s according to the owner request. Keep it public-safe and end with a newline. Deadline %s UTC.\n\n%s' "$OC_MEMORY_FILE" "$deadline" "$request")"
elif [[ -n "$native_session_id" ]]; then
  prompt="$(printf 'Current owner request\n%s\n\nNative thread restored. Check live changes. Work deadline %s UTC. Use OC_ISSUE_CONTEXT_FILE for history.' "$request" "$deadline")"
  if [[ -s "$runner_temp/oc-thread-delta.md" ]]; then
    prompt+=$'\n\nNew issue and review evidence\n'"$(cat "$runner_temp/oc-thread-delta.md")"
  fi
fi

# Old work branches may contain a previous controller contract. Keep their
# tracked files untouched and identify the current runner instructions.
export OC_OPERATOR_INSTRUCTIONS="$controller_root/.opencode/instructions.md"
if ! cmp -s "$OC_OPERATOR_INSTRUCTIONS" "$agent_cwd/.opencode/instructions.md"; then
  prompt+=$'\n\n'"This worktree carries older runner instructions. Read the current protocol in $OC_OPERATOR_INSTRUCTIONS first. The supplied work deadline governs this run."
fi

memory_metrics() {
  local total_kb available_kb cgroup_max cgroup_current
  if [[ -r /sys/fs/cgroup/memory.max && -r /sys/fs/cgroup/memory.current ]]; then
    cgroup_max="$(cat /sys/fs/cgroup/memory.max 2>/dev/null || true)"
    cgroup_current="$(cat /sys/fs/cgroup/memory.current 2>/dev/null || true)"
    if [[ "$cgroup_max" =~ ^[0-9]+$ && "$cgroup_current" =~ ^[0-9]+$ ]] && (( cgroup_max > 0 )); then
      total_kb=$((cgroup_max / 1024))
      available_kb=$(((cgroup_max - cgroup_current) / 1024))
      (( available_kb >= 0 )) || available_kb=0
      printf '%s %s\n' "$total_kb" "$available_kb"
      return 0
    fi
  fi
  total_kb="$(awk '/^MemTotal:/ {print $2; exit}' /proc/meminfo 2>/dev/null || true)"
  available_kb="$(awk '/^MemAvailable:/ {print $2; exit}' /proc/meminfo 2>/dev/null || true)"
  printf '%s %s\n' "$total_kb" "$available_kb"
}

runner_memory_snapshot() {
  local stamp total_kb available_kb
  stamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  read -r total_kb available_kb < <(memory_metrics)
  printf '[OC][DIAG] runner memory snapshot at %s\n' "$stamp"
  printf '[OC][DIAG] memory_total_kb=%s available_kb=%s\n' "$total_kb" "$available_kb"
  if [[ -r /sys/fs/cgroup/memory.current ]]; then
    printf '[OC][DIAG] cgroup_memory_current_bytes=%s\n' "$(cat /sys/fs/cgroup/memory.current)"
  fi
  if [[ -r /sys/fs/cgroup/memory.max ]]; then
    printf '[OC][DIAG] cgroup_memory_max_bytes=%s\n' "$(cat /sys/fs/cgroup/memory.max)"
  fi
  if [[ -r /sys/fs/cgroup/memory.events ]]; then
    awk '{printf "[OC][DIAG] cgroup_%s=%s\n",$1,$2}' /sys/fs/cgroup/memory.events
  fi
  ps -eo pid,ppid,rss,stat,comm --sort=-rss | head -n 8 | awk 'NR==1 {print "[OC][DIAG] top_processes:"} NR>1 {printf "[OC][DIAG] pid=%s ppid=%s rss_kb=%s stat=%s comm=%s\n",$1,$2,$3,$4,$5}'
}

stop_process_tree() {
  local root="$1" children pid
  children="$(ps -o pid= --ppid "$root" 2>/dev/null | awk 'NF {print $1}' || true)"
  while IFS= read -r pid; do
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    kill -TERM "$pid" 2>/dev/null || true
  done <<< "$children"
  sleep 2
  while IFS= read -r pid; do
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    kill -KILL "$pid" 2>/dev/null || true
  done <<< "$children"
  kill -TERM "$root" 2>/dev/null || true
  sleep 1
  kill -KILL "$root" 2>/dev/null || true
}

memory_guard() {
  local total_kb available_kb
  [[ -r /proc/meminfo ]] || return 0
  read -r total_kb available_kb < <(memory_metrics)
  [[ "$total_kb" =~ ^[0-9]+$ && "$available_kb" =~ ^[0-9]+$ && "$total_kb" -gt 0 ]] || return 0

  if (( available_kb * 100 <= total_kb * memory_reserve_percent )); then
    {
      printf '[OC][DIAG] memory reserve reached: available_kb=%s total_kb=%s reserve_percent=%s; stopping OpenCode early\n' \
        "$available_kb" "$total_kb" "$memory_reserve_percent"
      runner_memory_snapshot
      if [[ -r "/proc/$agent_pid/smaps_rollup" ]]; then
        printf '[OC][DIAG] opencode_smaps_rollup:\n'
        cat "/proc/$agent_pid/smaps_rollup"
      fi
    } >> "$memory_report_file"
    : > "$memory_stop_file"
    stop_process_tree "$agent_pid"
    return 1
  fi
  return 0
}

runner_memory_snapshot >> "$progress_log"
echo "[OC][attempt=$attempt] started route=$model_name" >> "$progress_log"
mkfifo "$fifo"
mkfifo "$display_fifo"
mkdir -p "$generated_artifact_dir"
printf 'OC_GENERATED_ARTIFACT_DIR=%s\n' "$generated_artifact_dir" >> "$GITHUB_ENV"

checkpoint_session_state() {
  [[ "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ ]] && return 0
  local verified durable=false
  verified="$(cat "$runner_temp/oc-verified-checkpoint" 2>/dev/null || true)"
  [[ -n "$verified" ]] && durable=true
  if [[ -s "${OC_SESSION_STATE_FILE:-}" ]]; then
    OC_SESSION_PHASE=working OC_SESSION_STATUS=active OC_SESSION_MILESTONE="heartbeat_$1" \
      OC_VERIFIED_CHECKPOINT="$verified" OC_SESSION_HEAD_SHA="${verified:-${OC_SESSION_START_SHA:-}}" \
      OC_DURABLE_WORK="$durable" bash "$controller_root/.github/scripts/record-oc-session-progress.sh" || true
  fi
}

heartbeat() {
  local elapsed last_native_export=0 next_checkpoint=300 sid snapshot rss_kb available_kb total_kb last_rss=0 last_sample=0 growth_per_min clock
  while kill -0 "$agent_pid" 2>/dev/null; do
    sleep "$heartbeat_interval"
    kill -0 "$agent_pid" 2>/dev/null || break
    elapsed=$(( $(date +%s) - start_epoch ))
    read -r total_kb available_kb < <(memory_metrics)
    rss_kb="$(ps -eo rss=,comm= | awk '$2 == "opencode" {sum += $1} END {print sum+0}')"
    growth_per_min=0
    if (( last_sample > 0 && rss_kb > last_rss )); then
      growth_per_min=$(((rss_kb - last_rss) * 60 / (elapsed - last_sample)))
    fi
    clock="$(printf '%02d:%02d:%02d' $((elapsed / 3600)) $(((elapsed % 3600) / 60)) $((elapsed % 60)))"
    printf '♥ %s | opencode %.1f GiB | available %.1f GiB\n' "$clock" "$(awk -v n="$rss_kb" 'BEGIN {printf "%.1f", n/1048576}' 2>/dev/null)" "$(awk -v n="$available_kb" 'BEGIN {printf "%.1f", n/1048576}' 2>/dev/null)" | tee -a "$progress_log"
    if [[ "$total_kb" =~ ^[0-9]+$ && "$available_kb" =~ ^[0-9]+$ ]] && (( available_kb * 100 <= total_kb * 30 || growth_per_min > 512000 )); then
      runner_memory_snapshot >> "$progress_log"
    fi
    last_rss="$rss_kb"
    last_sample="$elapsed"
    sid="$(cat "$native_session_id_file" 2>/dev/null || true)"
    if [[ ! "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ && "$sid" =~ ^ses_[A-Za-z0-9_-]+$ ]] && (( elapsed - last_native_export >= 300 )); then
      last_native_export="$elapsed"
      snapshot="$runner_temp/opencode-native-session-live-${TARGET_NUMBER:-0}.json"
      if (cd "$agent_cwd" && timeout --signal=TERM --kill-after=5s 60s "${opencode_isolated_env[@]}" opencode --standalone session export "$sid" > "$snapshot.tmp" 2>/dev/null) && [[ -s "$snapshot.tmp" ]]; then
        mv -f "$snapshot.tmp" "$snapshot"
      else
        rm -f "$snapshot.tmp"
      fi
    fi
    if (( elapsed >= next_checkpoint )); then
      timeout --signal=TERM --kill-after=5s "${OC_CHECKPOINT_TIMEOUT_SECONDS:-60}s" bash "$controller_root/.github/scripts/checkpoint-oc-working-tree.sh" "$agent_cwd" || true
      checkpoint_session_state "$elapsed"
      next_checkpoint=$((elapsed + 300))
    fi
  done
}

memory_watchdog() {
  while kill -0 "$agent_pid" 2>/dev/null; do
    sleep 2
    kill -0 "$agent_pid" 2>/dev/null || break
    memory_guard || break
  done
}

pushd "$agent_cwd" >/dev/null || exit 2
printf '%s\n' '[OC][LIVE] OpenCode session started; streaming safe activity summaries and tool actions.' | tee -a "$progress_log"
awk -f "$controller_root/.github/scripts/filter-opencode-live-output.awk" <"$display_fifo" | tee -a "$safe_log" &
filter_pid=$!
exec 3>"$display_fifo"
# Keep the workflow control files private to the controller.
agent_env=("${opencode_isolated_env[@]}")
touch "$runner_temp/oc-turn-start"
timeout --signal=TERM --kill-after=60s "${effective_timeout_seconds}s" "${agent_env[@]}" "${agent_cmd[@]}" < <(printf '%s\n' "$prompt") >"$fifo" 2>&1 3>&- &
agent_pid=$!
popd >/dev/null || exit 2

heartbeat 3>&- &
heartbeat_pid=$!
memory_watchdog 3>&- &
watchdog_pid=$!

stream_code=0
node "$controller_root/.github/scripts/oc-stream.mjs" "$native_session_id_file" "$candidate" "$start_epoch" "$native_session_id" < "$fifo" >&3 || stream_code=$?
exec 3>&-
wait "$filter_pid" 2>/dev/null || true
wait "$agent_pid"
exit_code=$?
kill "$heartbeat_pid" "$watchdog_pid" 2>/dev/null || true
wait "$heartbeat_pid" "$watchdog_pid" 2>/dev/null || true
heartbeat_pid="" watchdog_pid=""
native_session_id="$(cat "$native_session_id_file")"
memory_pressure_stop=false
[[ -f "$memory_stop_file" ]] && memory_pressure_stop=true

checkpoint_ok=false
for _ in 1 2; do
  if timeout --signal=TERM --kill-after=5s "${OC_CHECKPOINT_TIMEOUT_SECONDS:-60}s" bash "$controller_root/.github/scripts/checkpoint-oc-working-tree.sh" "$agent_cwd"; then
    checkpoint_ok=true
    break
  fi
done
agent_branch="$(git -C "$agent_cwd" branch --show-current)"
session_head_sha="$(git -C "$agent_cwd" rev-parse HEAD)"
verified="$(cat "$runner_temp/oc-verified-checkpoint" 2>/dev/null || true)"
durable_work=false
[[ -n "$verified" && "$verified" != "${OC_SESSION_START_SHA:-}" ]] && durable_work=true
clarification_required=false
for marker in "$agent_cwd/.opencode/NEEDS_CLARIFICATION.md" "$agent_cwd/.opencode/needs-clarification.md"; do
  if [[ -s "$marker" && "$marker" -nt "$runner_temp/oc-turn-start" ]]; then cp "$marker" "$OC_CLARIFICATION_FILE"; break; fi
done
elapsed=$(( $(date +%s) - start_epoch ))
agent_outcome=failure
result_state=failed
termination_reason=failed
if [[ "$memory_pressure_stop" == true ]]; then
  termination_reason=memory_pressure
elif (( exit_code == 124 || (exit_code == 137 && elapsed >= effective_timeout_seconds) )); then
  termination_reason="timeout"
elif (( exit_code >= 128 )); then
  termination_reason=signal
elif (( exit_code != 0 || stream_code != 0 )); then
  termination_reason=failed
  if [[ -s "$candidate.failure" ]]; then
    case "$(cat "$candidate.failure")" in
      provider_no_response) termination_reason=provider_no_response ;;
      provider_header_timeout) termination_reason=provider_header_timeout ;;
    esac
  fi
elif [[ "$checkpoint_ok" != true ]]; then
  termination_reason=checkpoint_failed
elif [[ -s "$OC_CLARIFICATION_FILE" ]]; then
  termination_reason=clarification
  clarification_required=true
  agent_outcome=clarification
  result_state=awaiting-input
elif [[ ! -s "$candidate" ]]; then
  termination_reason=missing_final_answer
elif grep -q '^OC-BLOCKED:' "$candidate"; then
  termination_reason=blocked
  mv "$candidate" "$runner_temp/oc-blocker.md"
elif mv "$candidate" "$final_response_file"; then
  echo '📄 Final response captured'
  termination_reason=completed
  agent_outcome=success
  result_state=completed
fi
timed_out=false
[[ "$termination_reason" == timeout ]] && timed_out=true
if [[ "$termination_reason" == timeout || "$termination_reason" == memory_pressure ]]; then
  [[ "$durable_work" == true ]] && result_state=checkpointed
fi
# An empty failed turn would replace the last useful session and replay the
# entire request on the next runner. Leave the previous recovery pointer intact.
if [[ ! "${OC_REQUEST_MODE:-}" =~ ^(remember|forget)$ && "$termination_reason" != provider_no_response && "$native_session_id" =~ ^ses_[A-Za-z0-9_-]+$ ]]; then
  export_path="$runner_temp/opencode-native-session-$attempt-${TARGET_NUMBER:-0}.json"
  snapshot="$runner_temp/opencode-native-session-live-${TARGET_NUMBER:-0}.json"
  if [[ "$memory_pressure_stop" != true ]] && (cd "$agent_cwd" && timeout --signal=TERM --kill-after=5s 60s "${opencode_isolated_env[@]}" opencode --standalone session export "$native_session_id" > "$export_path" 2>/dev/null) && [[ -s "$export_path" ]]; then
    native_session_export_file="$export_path"
  elif [[ -s "$snapshot" ]]; then
    native_session_export_file="$snapshot"
  fi
  if [[ -n "$native_session_export_file" ]]; then
    native_session_artifact="opencode-native-session-${TARGET_NUMBER:-0}-$native_session_id-sealed-${GITHUB_RUN_ATTEMPT:-1}"
  else
    echo "::warning::No new native export. Keeping the last verified recovery pointer."
  fi
fi
{
  printf 'agent_branch=%s\nsession_head_sha=%s\n' "$agent_branch" "$session_head_sha"
  printf 'termination_reason=%s\nclarification_required=%s\n' "$termination_reason" "$clarification_required"
  printf 'verified_checkpoint=%s\n' "$verified"
  printf 'agent_outcome=%s\n' "$agent_outcome"
  printf 'timed_out=%s\n' "$timed_out"
  printf 'memory_pressure_stop=%s\n' "$memory_pressure_stop"
  printf 'durable_work=%s\n' "$durable_work"
  printf 'safe_log_path=%s\n' "$safe_log"
  printf 'generated_artifact_dir=%s\n' "$generated_artifact_dir"
  printf 'native_session_id=%s\n' "${native_session_id:-}"
  printf 'native_session_export_file=%s\n' "${native_session_export_file:-}"
  printf 'native_session_artifact=%s\n' "${native_session_artifact:-}"
  printf 'attempt_elapsed_seconds=%s\n' "$elapsed"
  printf 'agent_exit_code=%s\n' "$exit_code"
  printf 'result_state=%s\n' "$result_state"
} >> "$output_file"

if [[ "$agent_outcome" == failure ]]; then
  (( exit_code != 0 )) && exit "$exit_code"
  exit 1
fi
exit 0
