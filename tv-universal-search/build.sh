#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/usr/local/lib/android/sdk}}"
BT="$SDK/build-tools/34.0.0"
JAR="$SDK/platforms/android-34/android.jar"

for f in "$BT/aapt2" "$BT/d8" "$BT/zipalign" "$BT/apksigner" "$JAR"; do
  test -x "$f" -o -f "$f" || { echo "Missing Android SDK component: $f" >&2; exit 1; }
done
command -v javac >/dev/null || { echo "JDK 17+ is required" >&2; exit 1; }
command -v keytool >/dev/null || { echo "keytool is required" >&2; exit 1; }

rm -rf build
mkdir -p build/gen build/classes build/dex

"$BT/aapt2" compile --dir res -o build/res.zip
"$BT/aapt2" link \
  -o build/linked.apk \
  -I "$JAR" \
  --manifest AndroidManifest.xml \
  --java build/gen \
  --min-sdk-version 23 \
  --target-sdk-version 34 \
  --version-code "${VERSION_CODE:-100}" \
  --version-name "${VERSION_NAME:-0.1.0}" \
  build/res.zip

javac -encoding UTF-8 --release 11 \
  -classpath "$JAR" \
  -d build/classes \
  $(find src build/gen -name '*.java' -print)

"$BT/d8" --release --min-api 23 --lib "$JAR" \
  --output build/dex \
  $(find build/classes -name '*.class' -print)

cp build/linked.apk build/unsigned.apk
(cd build/dex && zip -q ../unsigned.apk classes.dex)
"$BT/zipalign" -f 4 build/unsigned.apk build/aligned.apk

KEYSTORE="$ROOT/debug.keystore"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -storepass android -keypass android \
    -alias tvsearch -keyalg RSA -keysize 2048 -validity 10000 \
    -dname "CN=TV Search Debug" >/dev/null
fi

"$BT/apksigner" sign \
  --ks "$KEYSTORE" \
  --ks-pass pass:android \
  --key-pass pass:android \
  --out build/tv-search.apk \
  build/aligned.apk

"$BT/apksigner" verify --verbose build/tv-search.apk
echo "Built $ROOT/build/tv-search.apk"
