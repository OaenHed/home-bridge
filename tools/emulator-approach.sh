#!/usr/bin/env bash
#
# Drive an emulator home, so the geofence fires and the arrival offer
# can be watched.
#
#   tools/emulator-approach.sh
#
# That is the whole usage. Everything it needs it reads off the device.
# Verified working 2026-12-15 against the phone emulator.
#
#
# WHY A SCRIPT. The arrival offer - one glyph taking all nine slots,
# "Welcome home" under it - is the one part of the geofence that cannot
# be asserted in a unit test, because what is being checked is whether
# somebody in a driver's seat notices it. Fence and Homeward have tests;
# this covers the part a person has to look at.
#
# It cannot be done by setting a location once. FOUR separate things in
# the design say so, and every one of them cost an attempt to find:
#
#   1. Fence.inside starts NULL, so the first definite fix of a session
#      is never a crossing - otherwise opening the app at home would
#      announce an arrival to somebody who had been there all day. An
#      approach must establish OUTSIDE first, then cross in.
#
#   2. Fence.sees asks that the whole accuracy circle be on one side.
#      The emulated GPS always reports hAcc=5.0, so with the default
#      75m fence a fix is outside at >=80m, inside at <=70m, and says
#      NOTHING between. A walk that steps into that band stalls there.
#
#   3. Homecoming samples GPS_PROVIDER with minTime 3s. Fixes closer
#      together than that are dropped by the provider.
#
#   4. THE LAN VETO. Homeward only counts an arrival if the bridge was
#      NOT already answering - that is what tells a real approach from a
#      fix wobbling across the line on the driveway. A debug build bakes
#      the LAN address into BuildConfig from bridge.properties, and an
#      emulator sitting on the house network reaches it, so the veto
#      eats every arrival. This script cuts the emulator's network for
#      the approach and restores it afterwards, which is what a phone on
#      mobile data looks like thirty metres from the house.
#
#      Do NOT "fix" this by pointing the app at an unreachable address.
#      The veto is load-bearing and the fence was sized around it - see
#      docs/GEOFENCE.md, "the fence must be bigger than the wifi".
#
#
# RUN IT AS MANY TIMES AS YOU LIKE. It used to force-stop the app
# first, to work around a real bug: ControlTile armed the offer from
# LaunchedEffect(offerKey) where offerKey was id + ":" + caption, while
# the canvas never stopped offering - so a second arrival built an
# IDENTICAL key, the effect never re-ran, and the offer was silently
# skipped. Ignore one arrival and the next was invisible.
#
# Fixed by giving the offer's lifetime to whoever makes it: Announce
# puts it up, sits out its welcome and withdraws. The view just draws
# what the control is showing. See Announce.arrived and
# HomewardTest."an arrival nobody acted on does not silence the next
# one". The force-stop is gone with it.
#
#
# WHAT IT DOES NOT PROVE. That the veto works. To check that, pass
# --keep-network and expect the offer NOT to appear: the bridge answers,
# so the arrival is correctly suppressed.

set -euo pipefail

PACKAGE="com.bradallan.garagedoor.debug"
ACTIVITY="com.bradallan.garagedoor.ui.MainActivity"
PREFS="shared_prefs/home-settings.xml"

# The default from config/Geofence.kt, applied only when the fence has
# no radius of its own - the same fallback the app itself uses.
DEFAULT_RADIUS=75
DEFAULT_HIGHLIGHT=45

# What the emulated GPS always reports. Read back from dumpsys location,
# where every injected fix comes out as hAcc=5.0, rather than assumed.
EMULATOR_ACCURACY=5

# Longer than Homecoming's 3s minTime, so no rung is dropped.
STEP_SECONDS=4

# How long to wait for the app to SAY it arrived before giving up and
# restoring the network anyway.
#
# A ceiling, not a delay. The network goes back the moment the app
# records the arrival - see wait_for_arrival - because both ends of
# this are races and guessing a duration loses one or the other:
#
#   too SOON and the LAN probe that vetoes an arrival (2s connect
#   timeout, on a fix delivered at GPS's 3s cadence) succeeds, so the
#   arrival is suppressed exactly as designed and no offer appears
#
#   too LATE and the offer is on screen over a dead network, so the
#   first press - which is what the whole feature is FOR - fails with
#   "Can't reach the garage". The owner pressed 1.8s after the offer
#   appeared, which is simply what anybody does.
#
# Both were observed. There is no safe constant between them, so the
# script stops guessing and watches for the event.
ARRIVAL_TIMEOUT_SECONDS=15

ADB="${ADB:-}"
if [ -z "$ADB" ]; then
    if command -v adb >/dev/null 2>&1; then
        ADB="adb"
    elif [ -n "${LOCALAPPDATA:-}" ] && [ -x "$LOCALAPPDATA/Android/Sdk/platform-tools/adb.exe" ]; then
        ADB="$LOCALAPPDATA/Android/Sdk/platform-tools/adb.exe"
    else
        echo "adb not found. Set ADB=/path/to/adb" >&2
        exit 1
    fi
fi

SERIAL=""
DRY_RUN=0
CUT_NETWORK=1
QUICK=0
while [ $# -gt 0 ]; do
    case "$1" in
        --device) SERIAL="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        --keep-network) CUT_NETWORK=0; shift ;;
        --quick) QUICK=1; shift ;;
        -h|--help) sed -n '2,70p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown argument: $1" >&2; exit 1 ;;
    esac
done

adb_run() {
    if [ -n "$SERIAL" ]; then
        "$ADB" -s "$SERIAL" "$@"
    else
        "$ADB" "$@"
    fi
}

# Whether WE took the network away. Both of these are idempotent and
# read this rather than the flags, so the restore can be called from the
# walk, from the end, and from the trap without counting calls.
network_is_cut=0

cut_network() {
    if [ "$CUT_NETWORK" -eq 1 ] && [ "$DRY_RUN" -eq 0 ]; then
        adb_run shell svc wifi disable
        adb_run shell svc data disable
        network_is_cut=1
    fi
}

restore_network() {
    if [ "$network_is_cut" -eq 1 ]; then
        adb_run shell svc wifi enable >/dev/null 2>&1 || true
        adb_run shell svc data enable >/dev/null 2>&1 || true
        network_is_cut=0
    fi
}

# What the app has recorded about itself. Collected whether or not the
# trace is echoed to logcat, which is what makes it readable from here
# without touching a setting. See diag/TraceLog.
trace_lines() {
    adb_run shell run-as "$PACKAGE" cat files/trace.log 2>/dev/null |
        tr -d '\r' | wc -l | tr -d ' '
}

# Block until the app says an arrival happened, then let the caller put
# the network back.
#
# Watching the EVENT rather than sleeping a guessed interval is the
# whole point: by the time this line is written, the veto's probe has
# already run and failed, so restoring now cannot resurrect it - and
# the offer has only just gone up, so the press that follows has a
# live network. Nothing in between is safe.
# Polled hard, because the gap between the offer appearing and the
# network returning is a window in which a press FAILS - and the owner
# pressed 1.8s after the offer appeared, which is just what a person
# does. Each poll is an adb round trip of its own, so this is already
# close to as tight as it goes.
wait_for_arrival() {
    from="$1"
    tries=$((ARRIVAL_TIMEOUT_SECONDS * 3))
    while [ "$tries" -gt 0 ]; do
        if adb_run shell run-as "$PACKAGE" cat files/trace.log 2>/dev/null |
            tr -d '\r' | tail -n +"$((from + 1))" | grep -q "arrived,"; then
            return 0
        fi
        sleep 0.3
        tries=$((tries - 1))
    done
    return 1
}
# However this exits - finished, interrupted, failed - the emulator gets
# its network back. Leaving a dev device silently offline is a nasty
# thing to hand the next person.
trap restore_network EXIT

# -- where the fence actually is ---------------------------------------
#
# Read from the device rather than hardcoded, so this follows whatever
# centre was captured in Settings. A hardcoded pair would be a second
# answer to "where is home", free to disagree with the app's.

prefs() {
    adb_run shell run-as "$PACKAGE" cat "$PREFS" 2>/dev/null | tr -d '\r'
}

setting() {
    prefs | tr '<' '\n' | sed -n "s|^string name=\"$1\" *>||p" | head -1
}

WATCHED="$(setting 'home.watching')"
if [ -z "$WATCHED" ]; then
    echo "No device is watching for arrival." >&2
    echo "Settings -> the device -> turn its geofence on, then re-run." >&2
    exit 1
fi

CENTRE="$(setting "$WATCHED.geofence.centre")"
if [ -z "$CENTRE" ]; then
    echo "$WATCHED is watching, but has no fence centre." >&2
    echo "A centre is CAPTURED by standing there and pressing the button" >&2
    echo "in Settings - deliberately never typed. On an emulator, set the" >&2
    echo "location first (adb emu geo fix <lon> <lat>), then capture it." >&2
    exit 1
fi

RADIUS="$(setting "$WATCHED.geofence.metres")"
RADIUS="${RADIUS:-$DEFAULT_RADIUS}"
HIGHLIGHT="$(setting "$WATCHED.geofence.highlight")"
HIGHLIGHT="${HIGHLIGHT:-$DEFAULT_HIGHLIGHT}"

LAT="${CENTRE%%,*}"
LON="${CENTRE##*,}"

# The two thresholds Fence.sees actually applies, printed so the walk
# below can be read against them.
OUTSIDE_AT=$((RADIUS + EMULATOR_ACCURACY))
INSIDE_AT=$((RADIUS - EMULATOR_ACCURACY))

echo "watched device : $WATCHED"
echo "fence centre   : $LAT, $LON"
echo "fence radius   : ${RADIUS}m  (offer holds ${HIGHLIGHT}s once it fires)"
echo "reads outside  : >= ${OUTSIDE_AT}m      reads inside: <= ${INSIDE_AT}m"
echo "dead band      : ${INSIDE_AT}m - ${OUTSIDE_AT}m, where a fix says nothing"
echo

# -- the walk ----------------------------------------------------------
#
# Starts well beyond 150m and ends in the driveway. The first two rungs
# are both far outside on purpose: the first is swallowed by
# Fence.inside being null, so without a second the session would still
# not know which side it started on.
#
# 85 then 65 is the crossing, chosen to clear the dead band in one step.
# Anything landing between 70 and 80 reports nothing and the walk would
# appear to stall.
#
# --quick keeps only what the trigger REQUIRES: two fixes outside to
# settle which side we started on, then the crossing. The rungs between
# are realism, not mechanism, and at 4s each they put 40s between
# starting the script and anything happening - which is long enough to
# look away and miss it.
if [ "$QUICK" -eq 1 ]; then
    METRES="300 300 85 65"
else
    METRES="300 300 250 200 150 120 95 85 65 40 20 10"
fi

# Due north of the centre, so only the latitude moves. One axis is
# easier to check by eye against the emulator's own map than a diagonal.
METRES_PER_DEGREE_LAT=111320

fix_at() {
    awk -v lat="$LAT" -v m="$1" -v per="$METRES_PER_DEGREE_LAT" \
        'BEGIN { printf "%.7f", lat + (m / per) }'
}

if [ "$DRY_RUN" -eq 0 ]; then
    # Foreground, because Homecoming only watches while the screen is
    # up - that is the car product's whole trigger model, see
    # docs/GEOFENCE.md, "Two products, not one". Not a force-stop: this
    # leaves a running app exactly where it was.
    #
    # ORDER STILL MATTERS. Anything that starts the app has a startup
    # read in flight for a moment, and if the network is cut underneath
    # it that read lands late - right about when the network comes back
    # at the crossing - and draws the settled door over the offer. The
    # offer appears and vanishes within a second, which reads exactly
    # like it never fired. So: foreground, settle, THEN cut.
    # Only if it is not already the thing on screen.
    #
    # `am start` against an ALREADY-FOREGROUND singleTask activity is
    # not free: it drives a resume, which re-arms Homecoming - and
    # Homecoming.start() calls forget() on every fence, deliberately, so
    # that opening the app at home does not announce an arrival to
    # somebody who has been there all day. Fired underneath a walk that
    # is already in progress, that same forget() throws away the
    # "outside" this script just spent four fixes establishing, and the
    # crossing never happens. The script looked broken; it was starting
    # an app that was already started.
    if adb_run shell dumpsys activity activities 2>/dev/null |
        grep -q "ResumedActivity.*$PACKAGE"; then
        echo "App is already in front - leaving it alone."
    else
        echo "Bringing the app up and letting any startup read settle."
        adb_run shell am start -n "$PACKAGE/$ACTIVITY" >/dev/null
        sleep 6
    fi

    if [ "$CUT_NETWORK" -eq 1 ]; then
        echo "Cutting the emulator's network, so the LAN veto stands aside."
        echo "It comes back the moment the crossing lands, so the offer is"
        echo "pressable while it is on screen."
        cut_network
    else
        echo "Leaving the network up: the bridge will answer and the"
        echo "arrival SHOULD be vetoed. Expect no offer."
    fi
fi
echo

# Where the app's own record stands before the walk, so the wait after
# the crossing reads only what THIS run produced.
trace_before=0
if [ "$DRY_RUN" -eq 0 ]; then
    trace_before="$(trace_lines)"
fi

crossed=0
for m in $METRES; do
    at_lat="$(fix_at "$m")"
    if [ "$m" -ge "$OUTSIDE_AT" ]; then
        note="outside"
    elif [ "$m" -le "$INSIDE_AT" ]; then
        if [ "$crossed" -eq 0 ]; then
            note="INSIDE - this is the crossing, watch the screen"
            crossed=1
        else
            note="inside"
        fi
    else
        note="dead band - says nothing"
    fi
    printf '%4sm  %s, %s   %s\n' "$m" "$at_lat" "$LON" "$note"
    if [ "$DRY_RUN" -eq 0 ]; then
        adb_run emu geo fix "$LON" "$at_lat" >/dev/null

        # The network comes back the moment the app RECORDS the arrival,
        # rather than after any guessed interval. Both ends are races
        # and there is no safe constant between them - see
        # ARRIVAL_TIMEOUT_SECONDS.
        if [ "$crossed" -eq 1 ] && [ "$network_is_cut" -eq 1 ]; then
            if wait_for_arrival "$trace_before"; then
                restore_network
                echo "       ^ arrived - network back, the offer is pressable"
            else
                restore_network
                echo "       ^ no arrival recorded in ${ARRIVAL_TIMEOUT_SECONDS}s."
                echo "         Most likely the LAN veto: if the bridge was"
                echo "         reachable when the crossing landed, the arrival"
                echo "         is suppressed by design. Check the app's own"
                echo "         trace: adb shell run-as $PACKAGE cat files/trace.log"
            fi
        else
            sleep "$STEP_SECONDS"
        fi
    fi
done

echo
echo "Arrived. The offer holds ${HIGHLIGHT}s from the crossing, then the grid"
echo "comes back by itself - nothing has to tidy up after it."
echo
echo "What you should have seen:"
echo "  - one glyph at nine slots' worth of size, replacing the grid"
echo "  - the device's name and \"Welcome home\" on the status line"
echo "  - the colour and motion UNCHANGED from whatever the door was"
echo "    doing: arriving is news about the house, not about the door"
echo "  - a press on it works, and returns the grid as a consequence"
echo
echo "To capture it instead of watching:"
echo "  adb exec-out screencap -p > arrival.png     (within ${HIGHLIGHT}s)"
