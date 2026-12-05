#!/usr/bin/env bash
# Put the RELEASE build on a running emulator, so somebody can use the
# thing that is about to ship.
#
#   tools/try-release-on-emulator.sh [phone|car] [emulator-5554]
#
# Why this exists. Every fault found on the day of the first upload was a
# release-only fault, invisible to every debug build anybody had ever
# run:
#
#   - cleartext HTTP is blocked unless the manifest says otherwise, and
#     AGP injects that permission into DEBUG manifests for you. The
#     released app could not reach a bridge at all.
#   - BuildConfig's bridge address and token are forced empty in a
#     release build, so the first screen is blank where a debug build is
#     pre-filled. That is correct, and it is also a different first run
#     from the one that had been tested.
#
# Neither is a bug in the app. Both are the build type, which is exactly
# what nobody thinks to test.
#
# SIGNING. It signs with the standard Android debug key, not the upload
# key, because the signature is irrelevant to an emulator and the upload
# key's password has no business being in a script. The artifact is
# otherwise the release one, byte for byte.

set -euo pipefail

FLAVOUR="${1:-phone}"
case "$FLAVOUR" in
    phone|car) ;;
    *) echo "usage: $0 [phone|car] [serial]" >&2; exit 2 ;;
esac

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${LOCALAPPDATA:-$HOME}/Android/Sdk}"
ADB="$SDK/platform-tools/adb"
[ -x "$ADB" ] || ADB="$ADB.exe"

# Whichever build-tools is newest; zipalign and apksigner live there.
TOOLS="$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)"

# On Windows these are a mix of .exe and .bat, and a bare name finds
# neither from a shell that does not guess extensions. Ask for each one
# by name and get back something runnable.
tool() {
    local name="$1"
    for candidate in "$TOOLS/$name" "$TOOLS/$name.exe" "$TOOLS/$name.bat"; do
        if [ -x "$candidate" ] || [ -f "$candidate" ]; then
            echo "$candidate"
            return
        fi
    done
    echo "No $name in $TOOLS" >&2
    exit 1
}

SERIAL="${2:-}"
if [ -z "$SERIAL" ]; then
    SERIAL="$("$ADB" devices | awk '/\tdevice$/ { print $1; exit }')"
fi
if [ -z "$SERIAL" ]; then
    echo "No emulator or device is attached. Start one first." >&2
    exit 1
fi

CAP="$(tr '[:lower:]' '[:upper:]' <<< "${FLAVOUR:0:1}")${FLAVOUR:1}"
OUT="$REPO/car/app/build/outputs/apk/$FLAVOUR/release"

echo "==> building the ${FLAVOUR} release"
(cd "$REPO/car" && ./gradlew ":app:assemble${CAP}Release" --console=plain -q)

echo "==> signing with the debug key, for the emulator only"
"$(tool zipalign)" -p -f 4 \
    "$OUT/app-$FLAVOUR-release-unsigned.apk" \
    "$OUT/app-$FLAVOUR-release-debugsigned.apk"
"$(tool apksigner)" sign \
    --ks "$HOME/.android/debug.keystore" \
    --ks-pass pass:android --key-pass pass:android \
    --ks-key-alias androiddebugkey \
    "$OUT/app-$FLAVOUR-release-debugsigned.apk"

# The check that would have caught the one that mattered. A release APK
# with no cleartext permission cannot talk to a bridge on a home LAN.
echo "==> checking the release manifest permits cleartext"
if ! "$(tool aapt2)" dump xmltree \
        --file AndroidManifest.xml \
        "$OUT/app-$FLAVOUR-release-debugsigned.apk" \
        | grep -qi usesCleartextTraffic; then
    echo "REFUSING: the release manifest does not permit cleartext HTTP." >&2
    echo "          The bridge is an HTTP server on a LAN; this build" >&2
    echo "          cannot reach one. See app/src/main/AndroidManifest.xml." >&2
    exit 1
fi

echo "==> installing on $SERIAL"
# -r keeps whatever was set up. An install over a DEBUG-signed copy is
# refused outright - signatures differ - and the way through that is to
# uninstall, which is also the honest way to rehearse a first run.
if ! "$ADB" -s "$SERIAL" install -r "$OUT/app-$FLAVOUR-release-debugsigned.apk"; then
    echo
    echo "Install refused. If the message mentions signatures, a debug" >&2
    echo "build is already installed. Remove it and run this again:" >&2
    echo >&2
    echo "    adb -s $SERIAL uninstall com.bradallan.garagedoor" >&2
    exit 1
fi

"$ADB" -s "$SERIAL" shell am start -n com.bradallan.garagedoor/.ui.MainActivity > /dev/null
echo "==> running. Settings will be empty of any address: that is the point."
