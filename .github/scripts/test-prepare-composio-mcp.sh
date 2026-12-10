#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d "${RUNNER_TEMP:-/tmp}/composio-mcp-test-XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"

cat > "$tmp/bin/curl" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
output=""
while (($#)); do
  if [[ "$1" == -o ]]; then
    shift
    output="$1"
  fi
  shift
done
[[ -n "$output" ]]
printf '%s' "$COMPOSIO_TEST_RESPONSE" > "$output"
EOF
chmod +x "$tmp/bin/curl"

valid_response='{"session_id":"session_test-123","mcp":{"url":"https://backend.composio.dev/tool_router/session_mock/mcp","headers":{"Authorization":"Bearer session-only-value","x-api-key":"master-test-key","X-Other":"session-secondary"}}}'
PATH="$tmp/bin:$PATH" \
RUNNER_TEMP="$tmp" \
GITHUB_ENV="$tmp/valid-env" \
GITHUB_OUTPUT="$tmp/valid-output" \
COMPOSIO_API_KEY=master-test-key \
COMPOSIO_USER_ID=mock-user \
COMPOSIO_TEST_RESPONSE="$valid_response" \
bash "$root/.github/scripts/prepare-composio-mcp.sh" > "$tmp/valid-log"

grep -Fxq 'COMPOSIO_MCP_ENABLED=true' "$tmp/valid-env"
grep -Fxq 'mcp_url=https://backend.composio.dev/tool_router/session_mock/mcp' "$tmp/valid-output"
grep -Fq '"Authorization":"Bearer session-only-value"' "$tmp/valid-output"
grep -Fq '"X-Other":"session-secondary"' "$tmp/valid-output"
if grep -Fq 'master-test-key' "$tmp/valid-output"; then
  echo 'master Composio API key reached the MCP step output' >&2
  exit 1
fi
if grep -Fq 'x-api-key' "$tmp/valid-output"; then
  echo 'master Composio API key header was not removed' >&2
  exit 1
fi

invalid_response='{"session_id":"session_test-456","mcp":{"url":"https://backend.composio.dev/tool_router/session_mock/mcp","headers":{"Authorization":"Bearer invalid\r\nInjected: value"}}}'
PATH="$tmp/bin:$PATH" \
RUNNER_TEMP="$tmp" \
GITHUB_ENV="$tmp/invalid-env" \
GITHUB_OUTPUT="$tmp/invalid-output" \
COMPOSIO_API_KEY=master-test-key \
COMPOSIO_USER_ID=mock-user \
COMPOSIO_TEST_RESPONSE="$invalid_response" \
bash "$root/.github/scripts/prepare-composio-mcp.sh" > "$tmp/invalid-log"

grep -Fxq 'COMPOSIO_MCP_ENABLED=false' "$tmp/invalid-env"
grep -Fxq 'mcp_url=' "$tmp/invalid-output"
grep -Fxq 'mcp_headers_json={}' "$tmp/invalid-output"

echo 'session-backed Composio MCP header validation: OK'
