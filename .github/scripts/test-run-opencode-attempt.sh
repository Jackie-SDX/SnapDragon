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
  echo 1.18.32
  exit 0
fi
[[ "$1" == run ]] || exit 90
[[ "$(printenv OPENCODE_API_KEY || true)" == mock-provider-key ]] || exit 92
for forbidden in GITHUB_TOKEN GH_TOKEN UNIVERSAL_TOKEN COMPOSIO_API_KEY COMPOSIO_USER_ID COMPOSIO_MCP_URL COMPOSIO_MCP_HEADERS_JSON; do
  [[ -z "$(printenv "$forbidden" || true)" ]] || exit 93
done
[[ -f "$OPENCODE_CONFIG" && "$(stat -c '%a' "$OPENCODE_CONFIG")" == 600 ]] || exit 94
jq -e '.mcp.composio.type == "remote" and .mcp.composio.oauth == false and .mcp.composio.headers.Authorization == "Bearer mock-session"' "$OPENCODE_CONFIG" >/dev/null || exit 95
printf '%s\n' '{"type":"step_start","part":{}}'
printf '%s\n' '{"type":"reasoning","part":{"text":"Checking the isolated mock runtime."}}'
printf '%s\n' '{"type":"tool_use","part":{"tool":"bash","state":{"status":"running","input":{"command":"true"}}}}'
printf '%s\n' '{"type":"tool_use","part":{"tool":"bash","state":{"status":"completed","time":{"start":1000,"end":2500},"metadata":{"exit":0},"input":{"command":"true"}}}}'
printf '%s\n' '{"type":"text","part":{"text":"OC-DONE: mock complete master-secret-must-not-leak"}}'
EOF
cat > "$tmp/bin/npm" <<'EOF'
#!/usr/bin/env bash
exit 1
EOF
chmod +x "$tmp/bin/opencode" "$tmp/bin/npm"

cd "$controller"
PATH="$tmp/bin:$PATH" \
RUNNER_TEMP="$runner_temp" \
GITHUB_OUTPUT="$tmp/output" \
GITHUB_ENV="$tmp/env" \
GITHUB_REPOSITORY=example/repo \
TARGET_NUMBER=42 \
BASE_REF=main \
ATTEMPT=1 \
MODEL=mock/provider-model \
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
OC_MEMORY_RESERVE_PERCENT=40 \
bash .github/scripts/run-opencode-attempt.sh 1

grep -Fq 'agent_outcome=success' "$tmp/output"
grep -Fq 'clarification_required=false' "$tmp/output"
grep -Fq 'first model event at +' "$runner_temp/opencode-1-safe.log"
response="$runner_temp/opencode-final-response-1.md"
grep -Fq 'mock complete [REDACTED]' "$response"
if grep -R -Fq 'master-secret-must-not-leak' "$runner_temp/oc-generated" "$runner_temp/opencode-1-safe.log" "$response"; then
  echo 'credential text reached a generated log or response' >&2
  exit 1
fi
test -s "$runner_temp/oc-generated/controller/opencode-final-response-1.md"
echo 'OpenCode attempt native MCP, scoped environment, event stream, and artifact mock: OK'
