#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
logs="$root/.ai-flow/artifacts/ubuntu_setup_20261026"
cache="$HOME/.cache/adam-setup"
mkdir -p "$logs" "$cache"
exec >> "$logs/android_setup.log" 2>&1
printf 'RUNNING %s\n' "$(date -Is)" > "$logs/android.status"
trap 'result=$?; if (( result == 0 )); then state=PASS; else state=CHANGES_REQUIRED; fi; printf "%s exit=%s %s\n" "$state" "$result" "$(date -Is)" > "$logs/android.status"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
export PATH="$HOME/.local/bin:$PATH"
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:+$JAVA_TOOL_OPTIONS }-Djava.net.preferIPv4Stack=true"
export ANDROID_HOME="$HOME/.local/share/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export FLUTTER_SUPPRESS_ANALYTICS=true DART_SUPPRESS_ANALYTICS=true
download() {
    local archive="$1" checksum="$2"
    for attempt in 1 2 3 4 5 6 7 8; do
    if aria2c -c -x 16 -s 16 --min-split-size=1M --summary-interval=60 --console-log-level=warn \
    --timeout=30 --lowest-speed-limit=16K --retry-wait=3 --max-tries=8 \
    --checksum="sha-1=$checksum" \
    -d "$cache" -o "$archive" "https://dl.google.com/android/repository/$archive" \
    "https://redirector.gvt1.com/edgedl/android/repository/$archive"; then
        break
    fi
    (( attempt < 8 )) || exit 1
    done
}
archive=commandlinetools-linux-11076708_latest.zip
# Checksum từ repository2-1.xml chính thức; tools 12 chạy bằng JDK 17.
download "$archive" d313adb7aedccf6cf0cfca51ec180f0059f5f8f8
"$JAVA_HOME/bin/java" -version
if [[ ! -x "$ANDROID_HOME/cmdline-tools/12.0/bin/sdkmanager" ]]; then
    scratch="$(mktemp -d)"
    unzip -q "$cache/$archive" -d "$scratch"
    mkdir -p "$ANDROID_HOME/cmdline-tools"
    mv "$scratch/cmdline-tools" "$ANDROID_HOME/cmdline-tools/12.0"
    rmdir "$scratch"
fi
sdkmanager="$ANDROID_HOME/cmdline-tools/12.0/bin/sdkmanager"
"$sdkmanager" --sdk_root="$ANDROID_HOME" --licenses < <(yes)
if [[ ! -f "$ANDROID_HOME/ndk/27.0.12077973/source.properties" ]]; then
    download android-ndk-r27-linux.zip 5e5cd517bdb98d7e0faf2c494a3041291e71bdcc
    scratch="$(mktemp -d)"
    unzip -q "$cache/android-ndk-r27-linux.zip" -d "$scratch"
    mkdir -p "$ANDROID_HOME/ndk"
    if [[ -d "$ANDROID_HOME/ndk/27.0.12077973" ]]; then
        mv -T "$ANDROID_HOME/ndk/27.0.12077973" "$scratch/incomplete"
    fi
    mv -T "$scratch/android-ndk-r27" "$ANDROID_HOME/ndk/27.0.12077973"
    if [[ -d "$scratch/incomplete" ]]; then
        mv -T "$scratch/incomplete" "$cache/ndk-incomplete-$(date +%s)"
    fi
    rmdir "$scratch"
fi
python3 - "$ANDROID_HOME/ndk/27.0.12077973" <<'PY'
from pathlib import Path
import sys

directory = Path(sys.argv[1])
assert 'Pkg.Revision = 27.0.12077973' in (directory / 'source.properties').read_text()
metadata = directory / 'package.xml'
if not metadata.exists():
    metadata.write_text('''<?xml version="1.0" encoding="UTF-8"?>
<repository xmlns="http://schemas.android.com/repository/android/common/02" xmlns:generic="http://schemas.android.com/repository/android/generic/02" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<localPackage xmlns="" path="ndk;27.0.12077973" obsolete="false">
<type-details xsi:type="generic:genericDetailsType"/>
<revision><major>27</major><minor>0</minor><micro>12077973</micro></revision>
<display-name>NDK (Side by side) 27.0.12077973</display-name>
</localPackage></repository>''')
PY
"$sdkmanager" --sdk_root="$ANDROID_HOME" \
    'platform-tools' 'platforms;android-36' 'build-tools;35.0.0' 'ndk;27.0.12077973'
flutter --no-version-check config --android-sdk "$ANDROID_HOME"
flutter --no-version-check config --jdk-dir "$JAVA_HOME"
flutter --no-version-check doctor -v
cd "$root/Adam_face_tablet/apptest"
flutter --no-version-check build apk --debug
test -s build/app/outputs/flutter-apk/app-debug.apk
sha256sum build/app/outputs/flutter-apk/app-debug.apk > "$logs/android_apk.sha256"
