#!/usr/bin/env bash
set -euo pipefail

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export RUNNER_TEMP="$tmp"
export TARGET_NUMBER=42
export GITHUB_REPOSITORY=example/repo
export GITHUB_OUTPUT="$tmp/out"
export GITHUB_ENV="$tmp/env"
export GH_STUB_BODY="$tmp/issue-body"
export GH_STUB_COMMENTS="$tmp/comments.json"
export GH_STUB_TMP="$tmp"
printf 'Human issue text stays in the issue body.\n' > "$GH_STUB_BODY"
printf '[]\n' > "$GH_STUB_COMMENTS"

mkdir -p "$tmp/bin"
cat > "$tmp/bin/gh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == issue && "$2" == view ]]; then
  cat "$GH_STUB_BODY"
  exit 0
fi
[[ "$1" == api ]] || exit 2
shift
method=GET
endpoint=
body=
while (( $# )); do
  case "$1" in
    --method|-X) method="$2"; shift 2 ;;
    -f)
      arg="$2"
      body="$(printf '%s' "$arg" | sed 's/^body=//')"
      shift 2
      ;;
    --paginate|--slurp) shift ;;
    --jq) shift 2 ;;
    *) endpoint="$1"; shift ;;
  esac
done
case "$endpoint" in
  /repos/example/repo/issues/42/comments?*)
    jq -s '.' "$GH_STUB_COMMENTS"
    ;;
  /repos/example/repo/issues/42/comments)
    if [[ "$method" == POST ]]; then
      jq -cn --arg body "$body" '{id:7,user:{login:"github-actions[bot]"},body:$body}' > "$GH_STUB_TMP/comment.json"
      jq -s '.[0] + [.[1]]' "$GH_STUB_COMMENTS" "$GH_STUB_TMP/comment.json" > "$GH_STUB_TMP/comments-next.json"
      mv "$GH_STUB_TMP/comments-next.json" "$GH_STUB_COMMENTS"
      cat "$GH_STUB_TMP/comment.json"
    else
      exit 2
    fi
    ;;
  /repos/example/repo/issues/comments/7)
    if [[ "$method" == PATCH ]]; then
      jq --arg body "$body" 'map(if .id == 7 then .body = $body else . end)' "$GH_STUB_COMMENTS" > "$GH_STUB_TMP/comments-next.json"
      mv "$GH_STUB_TMP/comments-next.json" "$GH_STUB_COMMENTS"
      jq -cn --arg body "$body" '{id:7,user:{login:"github-actions[bot]"},body:$body}'
    else
      exit 2
    fi
    ;;
  /repos/example/repo/issues/42)
    if [[ "$method" == PATCH ]]; then
      printf '%s\n' "$body" > "$GH_STUB_BODY"
      printf '{}\n'
    else
      jq -cn --rawfile body "$GH_STUB_BODY" '{number:42,body:$body}'
    fi
    ;;
  *) echo "unexpected gh api endpoint: $endpoint" >&2; exit 2 ;;
esac
EOF
chmod +x "$tmp/bin/gh"
export PATH="$tmp/bin:$PATH"

cat > "$tmp/state.json" <<'JSON'
{"schema_version":2,"session_id":"oc-42","repository":"example/repo","issue":42,"base_ref":"main","active_branch":"oc/session-42","active_pr_number":0,"active_pr_url":"","active_head_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","goal":"run tests","milestone":"implementation","phase":"implementation","status":"active","state_revision":3,"target_repository":"Jackie-SDX/cpp-project-template","target_base":"main","target_branch":"oc/issue-152-conan2","completed_steps":[],"remaining_steps":[],"tests_run":[],"ci_runs":[],"research_sources":[],"warnings":[],"artifacts":[],"next_action":"run tests","durable_work":true,"last_verified_sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","last_verified_evidence":"test fixture","created_at":"2026-09-28T00:00:00Z","updated_at":"2026-09-28T00:00:00Z","last_processed_comment_id":1,"current_request":"/oc continue","last_run_id":null,"agent_attempt":1,"termination_reason":null,"native_session_id":"","native_session_run_id":null,"native_session_artifact":"","native_session_exported":false,"native_session_archive_branch":"","native_session_archive_path":"","native_session_archive_commit":"","last_checkpoint_at":"2026-09-28T00:00:00Z"}
JSON

SESSION_JSON="$(cat "$tmp/state.json")" OC_SESSION_STATE_FILE="$tmp/state.json" bash .github/scripts/oc-session-state.sh set >/dev/null
test "$(jq 'length' "$GH_STUB_COMMENTS")" = 1
grep -Fq '<!-- oc-session-state:v2 issue:42 -->' "$GH_STUB_COMMENTS"
grep -Fq 'Human issue text stays in the issue body.' "$GH_STUB_BODY"
if grep -Fq 'oc-session-memory' "$GH_STUB_BODY"; then echo 'session state leaked into issue body' >&2; exit 1; fi
if jq -e 'has("goal") or has("completed_steps") or has("native_session_archive_branch")' "$tmp/state.json" >/dev/null; then exit 1; fi

jq '.state_revision=4 | .phase="working" | .active_head_sha="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"' "$tmp/state.json" > "$tmp/state-next.json"
SESSION_JSON="$(cat "$tmp/state-next.json")" OC_SESSION_STATE_FILE="$tmp/state.json" bash .github/scripts/oc-session-state.sh set >/dev/null
test "$(jq 'length' "$GH_STUB_COMMENTS")" = 1
jq -e '.[0].body | contains("\"state_revision\":4")' "$GH_STUB_COMMENTS" >/dev/null

OC_TARGET_REPO=Jackie-SDX/cpp-project-template OC_SESSION_STATE_FILE="$tmp/loaded-state.json" bash .github/scripts/oc-session-state.sh load >/dev/null
jq -e '.state_revision == 4 and .active_head_sha == "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" and .current_request == "/oc continue"' "$tmp/loaded-state.json" >/dev/null
grep -Fq 'OC_SESSION_MEMORY_PERSISTED=true' "$GITHUB_ENV"
echo 'bot-comment durable session state contract: OK'
