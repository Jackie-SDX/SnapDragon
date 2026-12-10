#!/usr/bin/env bash
set -euo pipefail

disable_composio_mcp() {
  echo "::warning title=Composio optional integration unavailable::COMPOSIO_API_KEY is not configured; continuing without Composio MCP."
  printf 'COMPOSIO_MCP_ENABLED=false\n' >> "$GITHUB_ENV"
  printf 'mcp_url=\n' >> "$GITHUB_OUTPUT"
  printf 'mcp_headers_json={}\n' >> "$GITHUB_OUTPUT"
}


fail_composio_mcp() {
  echo "::warning title=Composio MCP unavailable::Session-backed Composio MCP could not be established; continuing without Composio tools."
  printf '%s\n' 'COMPOSIO_MCP_ENABLED=false' >> "$GITHUB_ENV"
  printf '%s\n' 'mcp_url=' >> "$GITHUB_OUTPUT"
  printf '%s\n' 'mcp_headers_json={}' >> "$GITHUB_OUTPUT"
  return 0
}
if [[ -z "${COMPOSIO_API_KEY:-}" ]]; then
  disable_composio_mcp
  exit 0
fi

response="$(mktemp "${RUNNER_TEMP:-/tmp}/composio-session.XXXXXX.json")"
trap 'rm -f "$response"' EXIT

resolved_user_id="${COMPOSIO_USER_ID:-}"
[[ -n "$resolved_user_id" ]] || {
  echo "::warning title=Composio user ID missing::COMPOSIO_USER_ID is not configured; continuing without Composio MCP."
  fail_composio_mcp
  exit 0
}
payload="$(jq -cn --arg user_id "$resolved_user_id" '{user_id:$user_id,mcp:true}')"

if ! curl -fsSL --retry 3 --retry-all-errors --connect-timeout 5 --max-time 20 \
  -X POST "https://backend.composio.dev/api/v3.1/tool_router/session" \
  -H "x-api-key: $COMPOSIO_API_KEY" \
  -H "Content-Type: application/json" \
  --data "$payload" -o "$response"; then
  fail_composio_mcp
  exit 0
fi

session_id="$(jq -er '.session_id // empty' "$response")" || {
  fail_composio_mcp
  exit 0
}
mcp_url="$(jq -er '.mcp.url // empty' "$response")" || {
  fail_composio_mcp
  exit 0
}
headers="$(jq -ec --arg master "$COMPOSIO_API_KEY" '
  .mcp.headers // {}
  | if type != "object" then error("mcp.headers is not an object") else . end
  | if all(to_entries[];
      (.key | test("^[A-Za-z0-9-]+$")) and
      (.value | type == "string") and
      ((.value | test("[\\r\\n]")) | not))
    then with_entries(select((.key | ascii_downcase) != "x-api-key" or .value != $master))
    else error("mcp.headers contains an invalid header")
    end
' "$response")" || {
  fail_composio_mcp
  exit 0
}

[[ "$mcp_url" =~ ^https://(app|backend)\.composio\.dev/tool_router/(v[0-9]+/)?[^/]+/mcp$ ]] || {
  echo "::warning title=Unexpected Composio MCP endpoint::Refusing an MCP URL outside Composio's hosted Tool Router domain."
  fail_composio_mcp
  exit 0
}

echo "::add-mask::$session_id"
echo "::add-mask::$mcp_url"
while IFS= read -r header_value; do
  [[ -n "$header_value" ]] && echo "::add-mask::$header_value"
done < <(jq -r 'to_entries[].value' <<<"$headers")
printf 'COMPOSIO_MCP_ENABLED=true\n' >> "$GITHUB_ENV"
{
  printf 'session_id=%s\n' "$session_id"
  printf 'mcp_url=%s\n' "$mcp_url"
  printf 'mcp_headers_json=%s\n' "$headers"
} >> "$GITHUB_OUTPUT"
echo "Composio session-backed native remote MCP endpoint prepared."
