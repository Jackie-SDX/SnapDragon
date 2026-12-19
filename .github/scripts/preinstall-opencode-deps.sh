#!/usr/bin/env bash
# Pre-install OpenCode's plugin dependency tree with real npm in every config
# directory OpenCode checks. This keeps plugin loading away from cold-runner
# npm resolution while preserving the V1 path for explicitly pinned V1 CLI use.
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

version_output="$(opencode --version 2>/dev/null | head -n 1 || true)"
if [[ "$version_output" =~ ([0-9]+\.[0-9]+\.[0-9]+) ]]; then
  version="${BASH_REMATCH[1]}"
else
  skip "could not determine the OpenCode version"
fi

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

version_major="${version%%.*}"
if (( version_major >= 2 )); then
  plugin_package="@opencode/plugin"
  plugin_version="${OPENCODE_PLUGIN_SDK_VERSION:-2.6.4}"
else
  plugin_package="@opencode-ai/plugin"
  plugin_version="$version"
fi
[[ "$plugin_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || skip "invalid plugin SDK version"
package_spec="$plugin_package@$plugin_version"

declare -A seen=()
ok=0
total=0
seed_dir=""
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
  # Reuse a clean SDK install on this runner. Never copy an existing project
  # dependency tree into another config directory.
  pristine=false
  if [[ ! -e "$dir/package.json" && ! -e "$dir/node_modules" && ! -e "$dir/package-lock.json" ]]; then
    pristine=true
    if [[ -n "$seed_dir" ]] && cp -a --reflink=auto "$seed_dir/package.json" "$seed_dir/node_modules" "$dir/"; then
      ok=$((ok + 1))
      continue
    fi
  fi
  [[ -f "$dir/package.json" ]] || printf '{"name":"opencode-deps","private":true}\n' > "$dir/package.json"
  package_dir="$dir/node_modules/$plugin_package"
  if (cd "$dir" && timeout --signal=TERM --kill-after=5s 60s npm install "$package_spec" --save-exact --prefer-offline --ignore-scripts --no-audit --no-fund --no-progress --fetch-retries=1 --fetch-timeout=20000 --loglevel=error >/dev/null 2>&1) \
     && [[ -f "$package_dir/package.json" ]]; then
    ok=$((ok + 1))
    if [[ "$pristine" == true && -z "$seed_dir" ]]; then seed_dir="$dir"; fi
  else
    echo "::warning title=OpenCode dependency pre-install incomplete::$dir; OpenCode will use its built-in installer there."
  fi
done

echo "[OC] OpenCode plugin dependencies pre-installed in $ok/$total config dirs (CLI v$version; SDK $plugin_version) in $((SECONDS - started))s"
exit 0
