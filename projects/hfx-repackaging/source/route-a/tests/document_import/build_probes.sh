#!/usr/bin/env bash
# Build two isolated, test-only APKs. No game assets or native libraries.
set -euo pipefail
: "${ANDROID_JAR:?Path to Android API 30 android.jar}"
root=$(cd "$(dirname "$0")/../.." && pwd)
out="$root/build/probes"
mkdir -p "$out"/{assets,classes}
cp "$root/../proof/HeroFighterX_maxed.hfxsave" "$out/assets/save.hfxsave"
cp "$root/tests/fixtures/heroFighterX.sol" "$out/assets/save.sol"
javac --release 8 -cp "$ANDROID_JAR" -d "$out/classes" "$root/tests/document_import/Probe.java"
d8 --lib "$ANDROID_JAR" --min-api 26 --output "$out" "$out"/classes/hfx/probe/*.class
if [[ ! -f "$out/key.jks" ]]; then
    keytool -genkeypair -alias probe -keystore "$out/key.jks" -storepass android -keypass android \
        -keyalg RSA -validity 365 -dname CN=Probe
fi
for variant in baseline fixed; do
    apk=$1
    shift
    pkg="hfx.probe.$variant"
    cat > "$out/AndroidManifest.xml" <<EOF
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="$pkg">
    <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="30" />
    <application>
        <activity android:name="hfx.probe.Probe" android:exported="true" />
        <provider android:name="hfx.probe.Probe\$Provider" android:authorities="$pkg.fixture" android:exported="false" />
    </application>
</manifest>
EOF
    unzip -p "$apk" classes.dex > "$out/classes2.dex"
    aapt package -f -M "$out/AndroidManifest.xml" -I "$ANDROID_JAR" -A "$out/assets" -F "$out/unsigned.apk"
    (cd "$out" && zip -q unsigned.apk classes.dex classes2.dex)
    zipalign -f 4 "$out/unsigned.apk" "$out/aligned.apk"
    apksigner sign --ks "$out/key.jks" --ks-pass pass:android --out "$out/$variant.apk" "$out/aligned.apk"
done
