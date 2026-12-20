#!/usr/bin/env bash
# Replay a failed continuation on an already divergent branch, then a successful new commit.
set -euo pipefail
[[ -f .github/scripts/run-opencode-attempt.sh && -f opencode.json ]]
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp"/{controller,runner,home,bin}
cp -R .github "$tmp/controller/"
mkdir -p "$tmp/controller/.opencode/plugins"
# The legacy worktree from issue 161 had no SDK ignore file.
cp .opencode/memory.md .opencode/instructions.md "$tmp/controller/.opencode/"
cp .opencode/plugins/agentic-observability.js "$tmp/controller/.opencode/plugins/"
cp opencode.json "$tmp/controller/"
cat >"$tmp/bin/gh" <<'SH'
#!/usr/bin/env bash
set -eu
case "$*" in
  'api --method PUT /repos/example/repo/contents/.opencode/memory.md --input -')
    jq -e '{content,sha}' > "$RUNNER_TEMP/profile-upload" ;;
  'api /repos/example/repo/contents/.opencode/memory.md?ref=main')
    cat "$RUNNER_TEMP/profile-upload" ;;
  'api --paginate --slurp '*) jq -s '.' "$RUNNER_TEMP/comments" ;;
  'api --method POST '*|'api --method PATCH '*|'api -X POST '*)
    for arg in "$@"; do if [[ "$arg" == body=* ]]; then body="${arg#body=}"; fi; done
    jq -cn --arg body "$body" '{id:7,user:{login:"github-actions[bot]"},body:$body}' > "$RUNNER_TEMP/response"
    jq -s '.[0]+[.[1]]' "$RUNNER_TEMP/comments" "$RUNNER_TEMP/response" >"$RUNNER_TEMP/next"
    mv "$RUNNER_TEMP/next" "$RUNNER_TEMP/comments"
    cat "$RUNNER_TEMP/response" ;;
  'auth setup-git'*) exit 0 ;;
  *) exit 1 ;;
esac
SH
cat >"$tmp/bin/opencode" <<'SH'
#!/usr/bin/env bash
if [[ $1 == --version ]]; then echo 'opencode v2.6.4'; exit 0; fi
if [[ $2 == session && $3 == import ]]; then touch "$RUNNER_TEMP/imported"; exit 0; fi
if [[ $2 == session && $3 == export ]]; then exit 1; fi
cat >"$RUNNER_TEMP/request"

printf '%s\n' '{"type":"step_start","sessionID":"ses_local","part":{"messageID":"m1"}}'
printf '%s\n' '{"type":"text","sessionID":"ses_local","part":{"messageID":"m1","text":"OC-STATUS: running checks"}}'
if [[ -e "$RUNNER_TEMP/invalid" ]]; then
  echo '<!DOCTYPE html><html>download page</html>' > broken.apk
  echo 'useful partial work' > analysis.txt
  touch "$OC_INCOMPLETE_FILE"
  printf '%s\n' '{"type":"text","sessionID":"ses_local","part":{"messageID":"m1","text":"The source returned HTML. I saved the analysis."}}'
  printf '%s\n' '{"type":"step_finish","sessionID":"ses_local","part":{"messageID":"m1","reason":"stop"}}'
  exit 0
fi
if [[ -e "$RUNNER_TEMP/succeed" ]]; then
  for n in 1 2; do
    printf '%s\n' '{"type":"tool_use","sessionID":"ses_local","part":{"messageID":"m1","tool":"shell","state":{"status":"error","error":"Access denied"}}}'
  done
  printf '%s\n' '{"type":"tool_use","sessionID":"ses_local","part":{"messageID":"m1","tool":"shell","state":{"status":"completed"}}}'
  echo '<html>old scratch</html>' > scratch.zip
  echo new > new-work
  git add new-work
  git commit -qm "agent-created commit"
  printf '%s\n' '{"type":"text","sessionID":"ses_local","part":{"messageID":"m1","text":"Backup check finished."}}'
  printf '%s\n' '{"type":"step_finish","sessionID":"ses_local","part":{"messageID":"m1","reason":"stop"}}'
  exit 0
fi
printf '%s\n' '{"type":"error","sessionID":"ses_local","error":{"message":"mock provider failure"}}'
exit 1
SH
printf '#!/bin/bash\nexit 1\n' >"$tmp/bin/npm"
chmod +x "$tmp"/bin/*
env -i HOME="$tmp/home" PATH="$tmp/bin:$PATH" GITHUB_SERVER_URL=https://github.com OC_PREVIOUS_PHASE=completed OC_PREVIOUS_STATUS=complete GH_TOKEN=only-a-local-git-test-fixture TMPDIR="$tmp" RUNNER_TEMP="$tmp/runner" GITHUB_ENV="$tmp/env" GITHUB_OUTPUT="$tmp/out" GITHUB_EVENT_PATH="$tmp/event" GITHUB_REPOSITORY="example/repo" GITHUB_RUN_ID=777 TARGET_NUMBER=42 OC_SESSION_BRANCH=oc/session-42 OC_SESSION_STATE_FILE="$tmp/state" OC_NATIVE_SESSION_ID=ses_local OC_NATIVE_SESSION_EXPORT_FILE="$tmp/import" OC_PROGRESS_INTERVAL_SECONDS=1 OPENCODE_AGENT_TIMEOUT_MINUTES=1 bash -eu -o pipefail <<'SH'
cd "$HOME/../controller"
printf '%s\n' '{"issue":{"number":42},"comment":{"body":"/oc check this change"}}' > "$GITHUB_EVENT_PATH"
echo '[]' >"$RUNNER_TEMP/comments"
echo '{}' > "$OC_NATIVE_SESSION_EXPORT_FILE"
git init -q -b main
git config user.name Test
git config user.email test@example.invalid
git add -A
git commit -qm base
export OC_INITIAL_SHA="$(git rev-parse HEAD)"
git checkout -qb oc/session-42
echo old > existing-work
git add existing-work
git commit -qm 'work already present before this request'
start_sha="$(git rev-parse HEAD)"
git checkout -q main
git init --bare -q "$HOME/origin"
git remote add origin "$HOME/origin"
git push -q origin main oc/session-42
git branch -D oc/session-42
node .github/scripts/oc-context.mjs request
export OC_REQUEST_FILE="$RUNNER_TEMP/oc-request.txt"
jq -n --arg start "$start_sha" '{schema_version:2,repository:"example/repo",issue:42,session_id:"oc-42",active_branch:"oc/session-42",active_head_sha:$start,phase:"completed",status:"complete",current_request:"",state_revision:9,native_session_id:"ses_local",native_session_exported:true,native_session_artifact:"prior-example",native_session_run_id:123}' > "$OC_SESSION_STATE_FILE"
bash .github/scripts/prepare-oc-session.sh
export OC_SESSION_START_SHA="$start_sha"
sed -n '/- name: Final status/,/- name: Clean up Composio session MCP/{/          set -euo pipefail/,/          exit 1/p;}' .github/workflows/opencode.yml > "$RUNNER_TEMP/status"
test -s "$RUNNER_TEMP/status"
output() { sed -n "s/^$1=//p" "$GITHUB_OUTPUT" | tail -1; }
for outcome in failure success; do
  : > "$GITHUB_OUTPUT"
  if [[ "$outcome" == success ]]; then
    touch "$RUNNER_TEMP/succeed"
    export GITHUB_RUN_ID=778
  fi
  rc=0
  bash .github/scripts/run-opencode-attempt.sh 1 >"$RUNNER_TEMP/log" 2>&1 || rc=$?
  test -e "$RUNNER_TEMP/imported"
  [[ "$(cat "$RUNNER_TEMP/request")" == "check this change" ]]
  export STORE_READY=true A1="$(output agent_outcome)" RESULT_STATE="$(output result_state)" ATTEMPT="$outcome"
  export ATTEMPT_HEAD="$(output session_head_sha)" OC_VERIFIED_CHECKPOINT="$(output verified_checkpoint)"
  export TERMINATION_REASON="$(output termination_reason)" OC_DURABLE_WORK="$(output durable_work)"
  [[ "$A1" == "$outcome" ]]
  bash .github/scripts/post-oc-result.sh
  export PHASE="$(output phase)" RESULT_PUBLISHED="$(output published)"
  export MEMORY_PERSISTED="$(output memory_persisted)" FINAL_RESPONSE_CAPTURED="$(output captured)"
  [[ "$MEMORY_PERSISTED" == true && "$RESULT_PUBLISHED" == true ]]
  jq -e '.native_session_run_id == 123 and .current_request == "check this change"' "$OC_SESSION_STATE_FILE"
  if grep -q "running checks" "$RUNNER_TEMP/comments"; then exit 1; fi
  if [[ "$outcome" == failure ]]; then
    [[ "$rc" == 1 && "$PHASE" == failed && "$OC_DURABLE_WORK" == false ]]
    test ! -e "$RUNNER_TEMP/opencode-final-response-1.md"
    [[ "$(git --git-dir="$HOME/origin" rev-parse oc/session-42)" == "$start_sha" ]]
    if DW1=true bash "$RUNNER_TEMP/status" 2>&1 | sed "s/::error::/expected failure: /"; then exit 1; fi
  else
    [[ "$rc" == 0 && "$PHASE" == completed && "$OC_DURABLE_WORK" == true ]]
    [[ "$(git --git-dir="$HOME/origin" rev-parse oc/session-42)" == "$ATTEMPT_HEAD" && "$ATTEMPT_HEAD" != "$start_sha" ]]
    grep -q 'Backup check finished' "$RUNNER_TEMP/comments"
    grep -q 'excluded a file' "$RUNNER_TEMP/comments"
    if git --git-dir="$HOME/origin" cat-file -e oc/session-42:scratch.zip 2>/dev/null; then exit 1; fi
    bash "$RUNNER_TEMP/status"
  fi
done

# Preference edits are also part of the same thread.
cp "$OC_SESSION_STATE_FILE" "$RUNNER_TEMP/state-before"
: > "$GITHUB_OUTPUT"
export OC_DEFAULT_BRANCH=main OC_REQUEST_MODE=remember GITHUB_RUN_ID=779
printf 'OC-DONE: prepared the preference.\n' > "$RUNNER_TEMP/opencode-final-response-1.md"
echo '- Prefer the ZIP link first.' >> "$RUNNER_TEMP/oc-memory.md"
bash .github/scripts/post-oc-result.sh
jq -e '.native_session_id == "ses_local" and .last_run_id == "779"' "$OC_SESSION_STATE_FILE"
[[ "$(output memory_persisted)" == true ]]
grep -q 'Updated and verified' "$RUNNER_TEMP/comments"
jq -r .content "$RUNNER_TEMP/profile-upload" | base64 -d | cmp - "$RUNNER_TEMP/oc-memory.md"

# The agent reports an incomplete result, while partial work still survives.
touch "$RUNNER_TEMP/invalid"
export OC_SESSION_START_SHA="$ATTEMPT_HEAD" GITHUB_RUN_ID=780 OC_REQUEST_MODE=request
: >"$GITHUB_OUTPUT"
if bash .github/scripts/run-opencode-attempt.sh 1 >"$RUNNER_TEMP/log" 2>&1; then exit 1; fi
[[ "$(output agent_outcome)" == failure && "$(output termination_reason)" == blocked ]]
grep -q 'source returned HTML' "$RUNNER_TEMP/oc-blocker.md"
git --git-dir="$HOME/origin" show oc/session-42:analysis.txt | grep -q 'useful partial work'
if git --git-dir="$HOME/origin" cat-file -e oc/session-42:broken.apk 2>/dev/null; then exit 1; fi
mkdir -p "$RUNNER_TEMP/oc-generated"
echo '<html>not an archive' > "$RUNNER_TEMP/oc-generated/asset.ZIP"
if node .github/scripts/oc-deliverables.mjs >"$RUNNER_TEMP/check" 2>&1; then exit 1; fi
grep -q 'package contains HTML' "$RUNNER_TEMP/check"
: > "$GITHUB_OUTPUT"
export A1=failure RESULT_STATE=failed TERMINATION_REASON=blocked
bash .github/scripts/post-oc-result.sh
[[ "$(output phase)" == failed && "$(output captured)" != true ]]
grep -q 'Incomplete' "$RUNNER_TEMP/comments"
grep -q 'source returned HTML' "$RUNNER_TEMP/comments"
SH
echo 'Continuation, remote checkpoint, delivery and final status: OK'
