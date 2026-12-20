#!/usr/bin/env bash
set -euo pipefail
: "${ANDROID_JAR:?Path to API 30 android.jar}"
cd "$(dirname "$0")/.."
out="build/bridge"
rm -rf "$out/classes"
mkdir -p "$out/classes"
javac --release 8 -cp "$ANDROID_JAR" -d "$out/classes" android/hfx/restart/*.java
d8 --lib "$ANDROID_JAR" --min-api 21 --output "$out" "$out"/classes/hfx/restart/*.class
