#!/usr/bin/env bash
# Builds and signs DashHubLegacyCompanion.apk without Gradle (API 19 compatible, v1 signed).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ANDROID_DIR="$ROOT/android"
BUILD="$ANDROID_DIR/build"
DIST="$ROOT/dist"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Android/Sdk}}"

if [ ! -d "$SDK" ]; then
  echo "Android SDK not found at $SDK (set ANDROID_HOME)" >&2
  exit 1
fi

BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -1)"
if [ -z "${BT:-}" ] || [ ! -x "$BT/aapt" ]; then
  echo "Android build-tools with aapt not found under $SDK/build-tools" >&2
  exit 1
fi
PLATFORM_JAR=""
for p in "$SDK"/platforms/android-31/android.jar "$SDK"/platforms/android-37.0/android.jar "$SDK"/platforms/android-*/android.jar; do
  if [ -f "$p" ]; then PLATFORM_JAR="$p"; break; fi
done
if [ -z "$PLATFORM_JAR" ]; then
  echo "Android platform android.jar not found under $SDK/platforms" >&2
  exit 1
fi

rm -rf "$BUILD"
mkdir -p "$BUILD/gen" "$BUILD/classes" "$BUILD/dex" "$BUILD/apk" "$DIST" "$ANDROID_DIR/keystore"

# Embed local renderer defaults (host/port/pairing code) when available.
python3 - "$BUILD/gen/com/dashhub/legacy/BuildDefaults.java" <<'PY'
import json, os, sys
out = sys.argv[1]
host, port, code = "192.168.1.10", 41080, "000000"
cfg = os.path.expanduser("~/.config/dashhub-legacy-companion/config.json")
if os.path.isfile(cfg):
    try:
        d = json.load(open(cfg, encoding="utf-8"))
        if str(d.get("host", "")) not in ("", "0.0.0.0", "127.0.0.1"):
            host = str(d.get("host"))
        port = int(d.get("port") or port)
        if d.get("pairingCode"):
            code = str(d["pairingCode"])
    except Exception:
        pass
env_host = os.environ.get("DASHHUB_LEGACY_HOST")
env_port = os.environ.get("DASHHUB_LEGACY_PORT")
env_code = os.environ.get("DASHHUB_LEGACY_PAIR_CODE")
if env_host: host = env_host
if env_port: port = int(env_port)
if env_code: code = env_code
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as f:
    f.write("package com.dashhub.legacy;\n\n")
    f.write("final class BuildDefaults {\n")
    f.write(f'    static final String HOST = "{host}";\n')
    f.write(f"    static final int PORT = {port};\n")
    f.write(f'    static final String PAIRING_CODE = "{code}";\n')
    f.write("    static final boolean TOUCH_ENABLED = true;\n")
    f.write("    private BuildDefaults() {}\n}\n")
print(f"defaults: {host}:{port} pairing code {code}")
PY

"$BT/aapt" package -f -m \
  -J "$BUILD/gen" \
  -M "$ANDROID_DIR/AndroidManifest.xml" \
  -S "$ANDROID_DIR/res" \
  -I "$PLATFORM_JAR" \
  -F "$BUILD/apk/resources.apk"

SOURCES="$BUILD/sources.txt"
: > "$SOURCES"
find "$ANDROID_DIR/src" -name '*.java' ! -name 'BuildDefaults.java' | sort >> "$SOURCES"
find "$BUILD/gen" -name '*.java' | sort >> "$SOURCES"

if ! javac -encoding UTF-8 -source 8 -target 8 \
  -bootclasspath "$PLATFORM_JAR" \
  -classpath "$PLATFORM_JAR" \
  -d "$BUILD/classes" @"$SOURCES" > "$BUILD/javac.log" 2>&1; then
  cat "$BUILD/javac.log" >&2
  exit 1
fi

# Verify javac actually produced classes.
if ! find "$BUILD/classes" -name '*.class' | grep -q .; then
  echo "javac produced no classes" >&2
  exit 1
fi

"$BT/d8" --min-api 19 --lib "$PLATFORM_JAR" --output "$BUILD/dex" $(find "$BUILD/classes" -name '*.class' | sort)

"$BT/aapt" package -f \
  -M "$ANDROID_DIR/AndroidManifest.xml" \
  -S "$ANDROID_DIR/res" \
  -I "$PLATFORM_JAR" \
  -F "$BUILD/apk/unsigned.apk"
(cd "$BUILD/dex" && "$BT/aapt" add "$BUILD/apk/unsigned.apk" classes.dex >/dev/null)

"$BT/zipalign" -f -p 4 "$BUILD/apk/unsigned.apk" "$BUILD/apk/aligned.apk"

KEYSTORE="$ANDROID_DIR/keystore/legacy-companion.jks"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -alias legacy -keyalg RSA -keysize 2048 \
    -validity 10000 -storepass dashhublegacy -keypass dashhublegacy \
    -dname "CN=DashHub Legacy Companion,O=Local,C=CO" >/dev/null
fi

APK="$DIST/DashHubLegacyCompanion.apk"
"$BT/apksigner" sign \
  --ks "$KEYSTORE" --ks-key-alias legacy \
  --ks-pass pass:dashhublegacy --key-pass pass:dashhublegacy \
  --min-sdk-version 19 \
  --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled false \
  --out "$APK" "$BUILD/apk/aligned.apk"

"$BT/apksigner" verify --verbose --min-sdk-version 19 "$APK" > "$BUILD/apksigner-verify.txt"
"$BT/aapt" dump badging "$APK" > "$BUILD/badging.txt"
sha256sum "$APK" > "$APK.sha256"
echo "Built $APK"
grep -E "package:|sdkVersion:|targetSdkVersion:|launchable-activity:" "$BUILD/badging.txt" | head -6
grep -E "Verified using v1|Verified using v2" "$BUILD/apksigner-verify.txt" || true
cat "$APK.sha256"
