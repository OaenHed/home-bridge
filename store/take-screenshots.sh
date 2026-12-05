#!/usr/bin/env bash
# Store screenshots, taken from a running emulator.
#
#   store/take-screenshots.sh [emulator-5554]
#
# Real pictures of a real build, rather than a mock-up: a listing that
# shows a screen nobody has run is a promise, and this one is three taps
# from being checked.
#
# TWO THINGS IT IS CAREFUL ABOUT.
#
# The aspect ratio. A Pixel screenshot is 1080x2400, which is 1:2.22, and
# Play refuses anything past 2:1. Cropping the status bar and the gesture
# bar brings it inside that and looks better besides - nobody needs to
# see the emulator's battery icon.
#
# What is on screen. The settings page shows the owner's LAN address AND
# the public address their bridge is reachable at, one above the other.
# A store listing is about as public as a thing gets, so the settings
# frame starts below both of them. Look at the output before uploading
# it; that is advice this script cannot follow for you.

set -euo pipefail

SDK="${ANDROID_HOME:-${LOCALAPPDATA:-$HOME}/Android/Sdk}"
ADB="$SDK/platform-tools/adb"
[ -x "$ADB" ] || ADB="$ADB.exe"

SERIAL="${1:-}"
if [ -z "$SERIAL" ]; then
    SERIAL="$("$ADB" devices | awk '/\tdevice$/ { print $1; exit }')"
fi
[ -n "$SERIAL" ] || { echo "No device attached." >&2; exit 1; }

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$REPO/store"
APP=com.bradallan.garagedoor
CROP="$OUT/crop.py"

# shoot <name> [top]
#
# [top] is where the frame begins, defaulting to just under the status
# bar. The settings shot passes a figure that puts the address block
# above it.
shoot() {
    "$ADB" -s "$SERIAL" exec-out screencap -p > "$OUT/$1.raw.png"
    python "$CROP" "$OUT/$1.raw.png" "$OUT/$1.png" "${2:-96}"
    rm -f "$OUT/$1.raw.png"
}

echo "==> the Home tile"
"$ADB" -s "$SERIAL" shell am start -n "$APP/.ui.MainActivity" > /dev/null
"$ADB" -s "$SERIAL" shell sleep 2
shoot home

echo "==> a device in Settings"
# The gear, then open the first device so the frame has something worth
# showing in it - the name, the switch, the icons.
"$ADB" -s "$SERIAL" shell input tap 828 713
"$ADB" -s "$SERIAL" shell sleep 2
"$ADB" -s "$SERIAL" shell input tap 985 1481
"$ADB" -s "$SERIAL" shell sleep 1

# 1100, and not a pixel less. Above that line are the LAN address and
# the public address of somebody's house, one under the other. This is
# the number that keeps them out of the picture; if the page layout
# changes, check the output and move it rather than trusting it.
shoot settings 1100

echo
echo "Look at both before uploading them."
