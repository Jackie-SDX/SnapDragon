#!/usr/bin/env bash
set -euo pipefail

source_root="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
controller="$tmp/controller"
runner_temp="$tmp/runner"
mkdir -p "$controller" "$runner_temp" "$tmp/bin"
cp -R "$source_root/.github" "$controller/"
cp "$source_root/opencode.json" "$controller/"
cp -R "$source_root/.opencode" "$controller/"

git -C "$controller" init -q
git -C "$controller" checkout -qb main
git -C "$controller" config user.name "OpenCode mock"
git -C "$controller" config user.email "mock@example.invalid"
git -C "$controller" add -A
git -C "$controller" commit -qm "fixture"
initial_sha="$(git -C "$controller" rev-parse HEAD)"

cat > "$tmp/bin/opencode" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == --version ]]; then
  echo "opencode-native v2.6.4"
  exit 0
fi
[[ "$1" == --standalone ]] || exit 89
printf '%s\n' "$*" >> "$OC_MOCK_ISOLATION_LOG"
shift
check_isolated_environment() {
  for forbidden in COMPOSIO_API_KEY COMPOSIO_USER_ID COMPOSIO_MCP_URL COMPOSIO_MCP_HEADERS_JSON; do
    [[ -z "$(printenv "$forbidden" || true)" ]] || exit 93
  done
  [[ -f "$OPENCODE_CONFIG" && "$(stat -c '%a' "$OPENCODE_CONFIG")" == 600 ]] || exit 94
  jq -e '.mcp.composio.type == "remote" and .mcp.composio.oauth == false and .mcp.composio.headers.Authorization == "Bearer mock-session"' "$OPENCODE_CONFIG" >/dev/null || exit 95
}
if [[ "$1" == session ]]; then
  check_isolated_environment
  case "${2:-}" in
    import)
      [[ -s "${3:-}" && "$4" == --directory && "$5" == "$PWD" ]] || exit 99
      exit 0 ;;
    export)
      [[ "${3:-}" == ses_mock_session ]] || exit 100
      printf '{"sessionID":"%s"}\n' "$3"
      exit 0 ;;
    *) exit 90 ;;
  esac
fi
[[ "$1" == run ]] || exit 90
printf '%s\n' "$@" > "$OC_MOCK_ARGS_FILE"
printf '%s\n' "$PWD" > "$OC_MOCK_CWD_FILE"
[[ "$(printenv OPENCODE_API_KEY || true)" == mock-provider-key ]] || exit 92
[[ "$(printenv GH_TOKEN || true)" == mock-github-token ]] || exit 96
[[ "$(printenv GITHUB_TOKEN || true)" == must-not-reach-model ]] || exit 97
[[ "$(printenv UNIVERSAL_TOKEN || true)" == obsolete-pat ]] || exit 98
check_isolated_environment
printf '%s\n' '{"type":"step_start","sessionID":"ses_mock_session","part":{"messageID":"msg_root"}}'
long_reasoning="$(printf '%0255d' 0 | tr '0' 'R')"
long_command="$(printf '%0230d' 0 | tr '0' 'C')"
long_status="$(printf '%0270d' 0 | tr '0' 'S')"
reasoning_text="$(printf 'Checking the isolated mock runtime. %s\nThe reasoning continues on this line.' "$long_reasoning")"
jq -cn --arg text "$reasoning_text" '{type:"reasoning",part:{text:$text}}'
jq -cn --arg command "$long_command" '{type:"tool_use",part:{tool:"bash",state:{status:"running",input:{command:$command}}}}'
jq -cn --arg command "$long_command" '{type:"tool_use",part:{tool:"bash",state:{status:"completed",time:{start:1000,end:2500},metadata:{exit:0},input:{command:$command}}}}'
jq -cn --arg suffix "$long_status" '{type:"text",part:{messageID:"msg_root",text:("OC-DONE: mock complete " + $suffix + " master-secret-must-not-leak")}}'
printf '%s\n' '{"type":"step_finish","sessionID":"ses_mock_session","part":{"messageID":"msg_root","reason":"stop"}}'
EOF
cat > "$tmp/bin/npm" <<'EOF'
#!/usr/bin/env bash
exit 1
EOF
chmod +x "$tmp/bin/opencode" "$tmp/bin/npm"
printf '{"sessionID":"ses_mock_session"}\n' > "$tmp/native-session.json"
cat > "$tmp/session-state.json" <<'EOF'
{"phase":"resuming","status":"active"}
EOF
export OC_SESSION_STATE_FILE="$tmp/session-state.json"
: > "$tmp/isolation.log"
long_reasoning="$(printf '%0255d' 0 | tr '0' 'R')"
long_command="$(printf '%0230d' 0 | tr '0' 'C')"
long_status="$(printf '%0270d' 0 | tr '0' 'S')"

cd "$controller"
PATH="$tmp/bin:$PATH" \
OC_MOCK_ARGS_FILE="$tmp/opencode-args" \
OC_MOCK_CWD_FILE="$tmp/opencode-cwd" \
OC_MOCK_ISOLATION_LOG="$tmp/isolation.log" \
RUNNER_TEMP="$runner_temp" \
GITHUB_OUTPUT="$tmp/output" \
GITHUB_ENV="$tmp/env" \
GITHUB_REPOSITORY=example/repo \
TARGET_NUMBER=42 \
BASE_REF=main \
ATTEMPT=1 \
MODEL=mock/provider-model \
VARIANT=mock-variant \
OC_NATIVE_SESSION_ID=ses_mock_session \
OC_NATIVE_SESSION_EXPORT_FILE="$tmp/native-session.json" \
OC_SESSION_PHASE=working \
OC_SESSION_STATUS=active \
GITHUB_RUN_ID=mock-run-id \
INITIAL_SHA="$initial_sha" \
OC_INITIAL_SHA="$initial_sha" \
OC_COMMAND_TEXT="/oc mock run" \
GH_TOKEN=mock-github-token \
GITHUB_TOKEN=must-not-reach-model \
UNIVERSAL_TOKEN=obsolete-pat \
OPENCODE_API_KEY=mock-provider-key \
COMPOSIO_API_KEY=master-secret-must-not-leak \
COMPOSIO_USER_ID=mock-user \
COMPOSIO_MCP_URL=https://backend.composio.dev/tool_router/session_mock/mcp \
COMPOSIO_MCP_HEADERS_JSON='{"Authorization":"Bearer mock-session"}' \
OPENCODE_AGENT_TIMEOUT_MINUTES=2 \
OC_JOB_BUDGET_SECONDS=600 \
OC_JOB_SAFETY_MARGIN_SECONDS=30 \
OC_JOB_START_EPOCH="$(date +%s)" \
OC_PROGRESS_INTERVAL_SECONDS=60 \
OC_MEMORY_RESERVE_PERCENT=10 \
bash .github/scripts/run-opencode-attempt.sh 1

grep -Fq 'agent_outcome=success' "$tmp/output"
grep -Fq 'clarification_required=false' "$tmp/output"
grep -Fq 'first model event at +' "$runner_temp/opencode-1-safe.log"
grep -Fq "$long_reasoning" "$runner_temp/opencode-1-safe.log"
grep -Fq 'The reasoning continues on this line.' "$runner_temp/opencode-1-safe.log"
grep -Fq "$long_command" "$runner_temp/opencode-1-safe.log"
grep -Fq "$long_status" "$runner_temp/opencode-1-safe.log"
if ! grep -Fq $'\033' "$runner_temp/opencode-1-safe.log"; then
  echo 'ANSI color codes missing from the OpenCode live output' >&2
  exit 1
fi
response="$runner_temp/opencode-final-response-1.md"
grep -Fq "mock complete $long_status [REDACTED]" "$response"
if grep -R -Fq 'master-secret-must-not-leak' "$runner_temp/oc-generated" "$runner_temp/opencode-1-safe.log" "$response"; then
  echo 'credential text reached a generated log or response' >&2
  exit 1
fi
test ! -e "$runner_temp/oc-generated/controller"
grep -Fxq -- "run" "$tmp/opencode-args"
grep -Fxq -- "--session" "$tmp/opencode-args"
grep -Fxq -- "ses_mock_session" "$tmp/opencode-args"
grep -Fxq -- "--format" "$tmp/opencode-args"
grep -Fxq -- "json" "$tmp/opencode-args"
grep -Fxq -- "--model" "$tmp/opencode-args"
grep -Fxq -- "--agent" "$tmp/opencode-args"
grep -Fxq -- "--thinking" "$tmp/opencode-args"
grep -Fxq -- "mock/provider-model#mock-variant" "$tmp/opencode-args"
if grep -Eq '^(--dir|--variant)$' "$tmp/opencode-args"; then
  echo "Unsupported OpenCode run flags reached the V2 CLI" >&2
  exit 1
fi
grep -Fq -- '--standalone session import' "$tmp/isolation.log"
grep -Fq -- '--standalone run' "$tmp/isolation.log"
grep -Fq -- '--standalone session export' "$tmp/isolation.log"
grep -Fxq "$runner_temp/opencode-agent-42" "$tmp/opencode-cwd"
grep -Fq 'opencode --standalone session import' "$source_root/.github/scripts/run-opencode-attempt.sh"
grep -Fq 'opencode --standalone session export' "$source_root/.github/scripts/run-opencode-attempt.sh"
grep -Fq 'native_session_id=ses_mock_session' "$tmp/output"
echo 'OpenCode attempt active-session isolation, V2 flags, MCP environment, event stream, and artifacts: OK'
