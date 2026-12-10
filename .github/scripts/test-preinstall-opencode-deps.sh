#!/usr/bin/env bash
set -euo pipefail

source_root="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/home/.opencode" "$tmp/config" "$tmp/agent/.opencode"

cat > "$tmp/bin/opencode" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' 'opencode-native v2.5.1'
EOF

cat > "$tmp/bin/npm" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >> "$OC_NPM_LOG"
[[ "$*" == *"@opencode/plugin@2.5.1"* ]] || exit 20
mkdir -p node_modules/@opencode/plugin
printf '%s\n' '{"name":"@opencode/plugin","version":"2.5.1"}' > node_modules/@opencode/plugin/package.json
EOF

chmod +x "$tmp/bin/opencode" "$tmp/bin/npm"
PATH="$tmp/bin:$PATH" \
HOME="$tmp/home" \
XDG_CONFIG_HOME="$tmp/config" \
OPENCODE_PLUGIN_SDK_VERSION=2.5.1 \
OC_NPM_LOG="$tmp/npm.log" \
bash "$source_root/.github/scripts/preinstall-opencode-deps.sh" "$tmp/agent" > "$tmp/output"

grep -Fq 'OpenCode plugin dependencies pre-installed in 3/3 config dirs (CLI v2.5.1; SDK 2.5.1)' "$tmp/output"
[[ "$(grep -c '@opencode/plugin@2.5.1' "$tmp/npm.log")" -eq 3 ]]
echo 'OpenCode V2 version parsing and plugin SDK pre-install: OK'
