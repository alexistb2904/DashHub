#!/usr/bin/env bash
# Builds the viewer without Gradle. With DASHHUB_ANDROID_KEYSTORE and DASHHUB_ANDROID_KEYSTORE_PASSWORD it signs the APK that
# DashHub serves (apps/server/dashhub/assets/old-tablet.apk). Without them it signs with a throwaway key, only to check the build.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"
SDK="${SDK//\\//}"
BUILD="$ROOT/android/build"
BT="$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)"
JAR="$(ls "$SDK"/platforms/android-*/android.jar | sort -V | tail -1)"
BAT=""
[ -f "$BT/d8.bat" ] && BAT=".bat"

rm -rf "$BUILD"
mkdir -p "$BUILD/gen" "$BUILD/classes" "$BUILD/dex"

"$BT/aapt" package -f -m -J "$BUILD/gen" -M "$ROOT/android/AndroidManifest.xml" -S "$ROOT/android/res" -I "$JAR" -F "$BUILD/unsigned.apk"
find "$ROOT/android/src" "$BUILD/gen" -name '*.java' -print0 |
  xargs -0 javac -nowarn -encoding UTF-8 -source 8 -target 8 -bootclasspath "$JAR" -d "$BUILD/classes"
find "$BUILD/classes" -name '*.class' -print0 | xargs -0 "$BT/d8$BAT" --release --min-api 10 --lib "$JAR" --output "$BUILD/dex"
(cd "$BUILD/dex" && "$BT/aapt" add "$BUILD/unsigned.apk" classes.dex >/dev/null)
"$BT/zipalign" -f -p 4 "$BUILD/unsigned.apk" "$BUILD/aligned.apk"

if [ -n "${DASHHUB_ANDROID_KEYSTORE:-}" ]; then
  KEYSTORE="$DASHHUB_ANDROID_KEYSTORE"
  OUT="$ROOT/../server/dashhub/assets/old-tablet.apk"
else
  KEYSTORE="$BUILD/throwaway.jks"
  DASHHUB_ANDROID_KEYSTORE_PASSWORD="throwaway"
  OUT="$BUILD/old-tablet.apk"
  keytool -genkeypair -keystore "$KEYSTORE" -alias dashhub -keyalg RSA -keysize 2048 -validity 2 \
    -storepass "$DASHHUB_ANDROID_KEYSTORE_PASSWORD" -dname "CN=DashHub build check"
fi
export DASHHUB_ANDROID_KEYSTORE_PASSWORD
# Android before 7 only reads the v1 signature.
"$BT/apksigner$BAT" sign --ks "$KEYSTORE" --ks-key-alias dashhub --ks-pass env:DASHHUB_ANDROID_KEYSTORE_PASSWORD \
  --min-sdk-version 10 --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
  --out "$OUT" "$BUILD/aligned.apk"
"$BT/apksigner$BAT" verify --min-sdk-version 10 "$OUT"
echo "Built $OUT"
