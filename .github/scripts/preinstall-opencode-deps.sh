#!/usr/bin/env bash
# Pre-install OpenCode's plugin dependency tree with real npm in every config
# directory OpenCode checks. This keeps the plugin while avoiding its slow,
# memory-heavy in-process install on cold runners.
set -uo pipefail

agent_cwd="${1:-}"
started=$SECONDS
budget_seconds=150

skip() {
  echo "[OC] OpenCode dependency pre-install skipped: $1"
  exit 0
}

[[ -n "$agent_cwd" && -d "$agent_cwd" ]] || skip "no agent directory"
command -v npm >/dev/null 2>&1 || skip "npm not available"
command -v timeout >/dev/null 2>&1 || skip "timeout utility not available"

version="$(opencode --version 2>/dev/null | head -n 1 | tr -d '[:space:]')"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || skip "could not determine the OpenCode version"

dirs=("${XDG_CONFIG_HOME:-$HOME/.config}/opencode")
[[ -d "$HOME/.opencode" ]] && dirs+=("$HOME/.opencode")
if [[ -d "$agent_cwd/.opencode" ]]; then
  if git -C "$agent_cwd" ls-files --error-unmatch .opencode/package.json >/dev/null 2>&1; then
    echo "[OC] OpenCode dependency pre-install: leaving tracked .opencode/package.json to OpenCode"
  else
    dirs+=("$agent_cwd/.opencode")
  fi
fi
[[ -n "${OPENCODE_CONFIG_DIR:-}" && -d "$OPENCODE_CONFIG_DIR" ]] && dirs+=("$OPENCODE_CONFIG_DIR")

declare -A seen=()
ok=0
total=0
for dir in "${dirs[@]}"; do
  [[ -n "${seen[$dir]:-}" ]] && continue
  seen[$dir]=1
  total=$((total + 1))
  if (( SECONDS - started >= budget_seconds )); then
    echo "::warning title=OpenCode dependency pre-install budget reached::Skipping $dir; OpenCode will use its built-in installer there."
    continue
  fi
  mkdir -p "$dir" || {
    echo "::warning title=OpenCode dependency pre-install incomplete::$dir could not be created; OpenCode will use its built-in installer there."
    continue
  }
  [[ -e "$dir/.gitignore" ]] || printf 'node_modules\npackage.json\npackage-lock.json\nbun.lock\n' > "$dir/.gitignore"
  [[ -f "$dir/package.json" ]] || printf '{"name":"opencode-deps","private":true}\n' > "$dir/package.json"
  if (cd "$dir" && timeout --signal=TERM --kill-after=5s 60s npm install "@opencode-ai/plugin@$version" --ignore-scripts --no-audit --no-fund --no-progress --fetch-retries=1 --fetch-timeout=20000 --loglevel=error >/dev/null 2>&1) \
     && [[ -f "$dir/node_modules/@opencode-ai/plugin/package.json" ]]; then
    ok=$((ok + 1))
  else
    echo "::warning title=OpenCode dependency pre-install incomplete::$dir; OpenCode will use its built-in installer there."
  fi
done

echo "[OC] OpenCode plugin dependencies pre-installed in $ok/$total config dirs (v$version) in $((SECONDS - started))s"
exit 0
