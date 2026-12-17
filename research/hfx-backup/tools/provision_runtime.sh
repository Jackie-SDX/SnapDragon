#!/usr/bin/env bash
set -euo pipefail
: "${RUNNER_TEMP:?GitHub runner required}"
d="$RUNNER_TEMP/hfx-sdk"
mkdir -p "$d/flex" "$d/ruffle"
cd "$d"
fetch() { curl --fail --location --silent --show-error --retry 1 --max-time 120 -o "$2" "$1"; }
fetch 'https://github.com/ruffle-rs/ruffle/releases/download/v0.8.0/ruffle-0.8.0-linux-x86_64.tar.gz' ruffle.tar.gz
echo '3b11e856b7676fd95ec96175e252675b9a0dfdf9fe4de802f5a4196a399bfb79  ruffle.tar.gz' | sha256sum -c -
tar -xzf ruffle.tar.gz -C ruffle
flexurl='https://archive.apache.org/dist/flex/4.16.1/binaries/apache-flex-sdk-4.16.1-bin.tar.gz'
fetch "$flexurl" flex.tar.gz
fetch "$flexurl.sha512" flex.sha512
python3 - <<'PY'
import re,hashlib,pathlib
s=pathlib.Path("flex.sha512").read_text()
m=re.search(r"(?i)\b[0-9a-f]{128}\b",s)
if not m:
    raise SystemExit("unrecognized official Flex SHA512")
got=hashlib.sha512(pathlib.Path("flex.tar.gz").read_bytes()).hexdigest()
if got!=m.group().lower():
    raise SystemExit("Flex checksum mismatch")
print("Flex checksum verified:",got)
PY
tar -xzf flex.tar.gz -C flex --strip-components=1
fetch 'https://media.githubusercontent.com/media/Ghenghis/Svony-Studio/c8be0ad99763291781e65a4d279d45d0ec59c77b/resources/flashlib/playerglobal11_1.swc' playerglobal.swc
echo '2bbd5ffff3bb20c117db7206080079479b04c4b55d68dd21ab31b6566c99fb6b  playerglobal.swc' | sha256sum -c -
test "$(stat -c %s playerglobal.swc)" = 337288
unzip -t playerglobal.swc >/dev/null
cat > minconf.xml <<EOF
<flex-config>
 <target-player>11.1</target-player>
 <swf-version>13</swf-version>
 <compiler>
  <external-library-path><path-element>$d/playerglobal.swc</path-element></external-library-path>
  <library-path><path-element>$d/flex/frameworks/libs</path-element></library-path>
 </compiler>
</flex-config>
EOF
# Install only the graphics/display dependencies needed by this harness.
sudo apt-get update -qq
sudo apt-get install -y -qq xvfb xauth libegl1 libgles2 libgl1-mesa-dri libxkbcommon-x11-0 libasound2t64
test -x "$d/flex/bin/mxmlc"
ruffle="$(find "$d/ruffle" -type f -name ruffle -print -quit)"
test -x "$ruffle"
if [[ -n "${JAVA_HOME_11_X64:-}" ]]; then
  echo "JAVA_HOME=$JAVA_HOME_11_X64" >> "$GITHUB_ENV"
  echo "$JAVA_HOME_11_X64/bin" >> "$GITHUB_PATH"
fi
echo "FLEX_HOME=$d/flex" >> "$GITHUB_ENV"
echo "HFX_CONF=$d/minconf.xml" >> "$GITHUB_ENV"
echo "RUFFLE=$ruffle" >> "$GITHUB_ENV"
echo 'Runtime toolchain verified and configured'
