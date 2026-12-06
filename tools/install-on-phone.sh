#!/usr/bin/env bash
# Put a build on the phone, without going through Play.
#
#   tools/install-on-phone.sh                 # debug, over adb
#   tools/install-on-phone.sh --serve         # no adb: publish it for the phone to fetch
#   tools/install-on-phone.sh <serial>        # when more than one thing is attached
#
# WHY SIDELOAD. A Play internal release costs an upload, a rollout, a
# wait, and a version code that is consumed forever. For a feature you
# test by walking around the garden, that loop is longer than the test.
#
# WHY THE DEBUG BUILD. It has its own package name - see
# applicationIdSuffix - so it installs BESIDE the one from Play instead
# of demanding it be uninstalled, and nothing you already have is
# disturbed. It also carries the location permission that the shipped
# app deliberately does not, which is what lets a geofence be built and
# carried around before anybody decides to ship that permission.
#
# A release APK will NOT install over the Play copy: Play App Signing
# means the installed one is signed by Google's key, not the upload key
# here, and Android refuses the swap. Use Internal app sharing in the
# Console if the exact shipped artefact is what needs testing.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-${LOCALAPPDATA:-$HOME}/Android/Sdk}"
ADB="$SDK/platform-tools/adb"
[ -x "$ADB" ] || ADB="$ADB.exe"

APK="$REPO/car/app/build/outputs/apk/phone/debug/app-phone-debug.apk"
PACKAGE=com.bradallan.garagedoor.debug

SERVE=no
SERIAL=""
for argument in "$@"; do
    case "$argument" in
        --serve) SERVE=yes ;;
        *) SERIAL="$argument" ;;
    esac
done

echo "==> building"
(cd "$REPO/car" && ./gradlew :app:assemblePhoneDebug --console=plain -q)

# ---------------------------------------------------------------- serve
#
# The way in when adb cannot see the phone at all - a locked-down laptop,
# a missing driver, no cable to hand. The Pi already sits on the same
# network and can hand the file over; the phone fetches it in a browser
# and installs it.
if [ "$SERVE" = yes ]; then
    PI="${GARAGE_PI:-pi@192.168.1.126}"
    KEY="${GARAGE_PI_KEY:-$HOME/.ssh/bridge_ed25519}"
    PORT="${APK_PORT:-8099}"
    if [ ! -f "$KEY" ]; then
        echo "No ssh key at $KEY. Point GARAGE_PI_KEY at yours." >&2
        exit 1
    fi

    echo "==> copying to $PI"
    scp -q -i "$KEY" "$APK" "$PI:~/home-bridge.apk"

    ADDRESS="$(ssh -i "$KEY" "$PI" "hostname -I | awk '{print \$1}'")"
    echo
    echo "    On the phone, open:"
    echo
    echo "        http://$ADDRESS:$PORT/home-bridge.apk"
    echo
    echo "    The browser will ask to be allowed to install apps. Say yes."
    echo "    This server stops by itself after ten minutes."
    echo
    # Short-lived on purpose: a file server left running on a bridge is
    # a thing nobody remembers starting.
    ssh -i "$KEY" "$PI" \
        "cd ~ && timeout 600 python3 -m http.server $PORT --bind 0.0.0.0" || true
    exit 0
fi

# ------------------------------------------------------------------ adb
if [ -z "$SERIAL" ]; then
    # A phone rather than an emulator: emulator serials all start the
    # same way, and installing the walking-around build onto a virtual
    # device helps nobody.
    SERIAL="$("$ADB" devices | awk '/\tdevice$/ && $1 !~ /^emulator-/ { print $1; exit }')"
fi

if [ -z "$SERIAL" ]; then
    cat >&2 <<'HELP'
No phone attached.

On the phone, once:
  Settings > About phone > tap "Build number" seven times
  Settings > System > Developer options > USB debugging, ON
  Re-plug the cable; accept "Allow USB debugging?" and tick "always"

If the laptop still cannot see it, it is probably policy rather than
anything you did. Two ways round:

  Wireless, no cable:
    Developer options > Wireless debugging > ON
    "Pair device with pairing code" gives a code and a port, then:
        adb pair <phone-ip>:<pair-port>     (enter the code)
        adb connect <phone-ip>:<debug-port>
    Both ports are on that screen, and they are different numbers.

  No adb at all:
    tools/install-on-phone.sh --serve
    The Pi hands the file over and the phone fetches it in a browser.
HELP
    exit 1
fi

echo "==> installing on $SERIAL"
"$ADB" -s "$SERIAL" install -r "$APK"
"$ADB" -s "$SERIAL" shell am start -n "$PACKAGE/com.bradallan.garagedoor.ui.MainActivity" > /dev/null
echo "==> running. It is the one named Home with .debug in its package."
