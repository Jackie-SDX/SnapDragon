#!/usr/bin/env bash
set -euo pipefail
: "${ANDROID_JAR:?Path to API 30 android.jar}"
cd "$(dirname "$0")/../.."
out=build/restart-test13
mkdir -p "$out/classes"
javac --release 8 -cp "$ANDROID_JAR:build/bridge/classes" -d "$out/classes" tests/restart/Probe.java tests/restart/AppEntry.java
d8 --lib "$ANDROID_JAR" --classpath build/bridge/classes --min-api 21 --output "$out" "$out"/classes/hfx/probe/*.class "$out"/classes/air/com/adobe/appentry/*.class
apk=build/HeroFighterX_RouteA-r13-arm64.apk
unzip -p "$apk" classes2.dex > "$out/classes2.dex"
# Extract the production launcher without the native AIR dependencies.
: "${APKTOOL:?Path to Apktool 2.12.1 jar}"
decoded=${DECODED_APK:-"$out/decoded"}
if [[ -z "${DECODED_APK:-}" ]]; then
    java -jar "$APKTOOL" d -f -r --no-assets "$apk" -o "$decoded"
fi
entry=air/com/martialstudio/herofighterx1/AIRAppEntry.smali
mkdir -p "$out/launcher/smali/$(dirname "$entry")"
cp "$decoded/apktool.yml" "$decoded/AndroidManifest.xml" "$decoded/resources.arsc" "$out/launcher/"
cp "$decoded/smali/$entry" "$out/launcher/smali/$entry"
java -jar "$APKTOOL" b -f "$out/launcher" -o "$out/launcher.apk"
unzip -p "$out/launcher.apk" classes.dex > "$out/classes3.dex"
cmp "$out/classes2.dex" build/bridge/classes.dex
cat > "$out/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="hfx.restart.test13">
    <uses-sdk android:minSdkVersion="21" android:targetSdkVersion="36"/>
    <application>
        <activity android:name="air.com.martialstudio.herofighterx1.AIRAppEntry" android:exported="true" android:launchMode="singleTask">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
        <activity android:name="hfx.restart.RestartActivity" android:process=":hfx_restart"
            android:theme="@android:style/Theme.Black.NoTitleBar.Fullscreen" android:exported="false"/>
    </application>
</manifest>
XML
aapt package -f -M "$out/AndroidManifest.xml" -I "$ANDROID_JAR" -F "$out/unsigned.apk"
(cd "$out" && zip -q unsigned.apk classes.dex classes2.dex classes3.dex)
if [[ ! -f "$out/key.jks" ]]; then
    keytool -genkeypair -alias probe -keystore "$out/key.jks" -storepass android -keypass android \
        -keyalg RSA -validity 365 -dname CN=Probe
fi
zipalign -f 4 "$out/unsigned.apk" "$out/aligned.apk"
apksigner sign --ks "$out/key.jks" --ks-pass pass:android --out "$out/probe.apk" "$out/aligned.apk"
adb install --no-incremental -r "$out/probe.apk"
adb shell pm clear hfx.restart.test13
adb shell input keyevent KEYCODE_WAKEUP
adb shell wm dismiss-keyguard
since=$(adb shell date '+%m-%d\ %H:%M:%S.000' | tr -d '\r')
adb shell am start -n hfx.restart.test13/air.com.martialstudio.herofighterx1.AIRAppEntry
for ((i=0;i<60;i++)); do
    sleep 2
    adb logcat -d -T "$since" -s HFXRestart > "$out/probe.log"
    if grep -Eq 'PASS|FAIL' "$out/probe.log"; then break; fi
done
sleep 4
adb logcat -d -T "$since" -s HFXRestart | tee "$out/probe.log"
grep -q 'Wrong ticket ignored' "$out/probe.log"
[[ $(grep -c 'Confirmed import signal' "$out/probe.log") -eq 1 ]]
grep -q 'PASS' "$out/probe.log"
! grep -q 'FAIL' "$out/probe.log"
