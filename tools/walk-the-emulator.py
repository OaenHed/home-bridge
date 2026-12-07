#!/usr/bin/env python3
"""Walk an emulator out of a geofence and back in again.

    tools/walk-the-emulator.py --centre 43.6532,-79.3832

WHY THIS EXISTS. The fence is the one feature that cannot be tested by
pressing anything: it needs the device to MOVE, across a line, having
been definitely outside it beforehand. On real hardware that is a walk
down the road with a phone held awake, which is a fine way to measure
GPS once and a terrible way to check a code change.

WHAT IT DOES. Feeds the emulator a sequence of positions along one
bearing - out from the centre to --out metres, then back in - using
`adb emu geo fix`, which injects them into the GPS provider the app
actually listens to. It prints the distance at each step so the log on
screen can be read against it.

NOTE THE ARGUMENT ORDER. `geo fix` takes LONGITUDE first. Getting it the
wrong way round puts you in the sea off west Africa, which at least
fails obviously.

WHAT TO EXPECT, and the three conditions that are easy to get wrong:

  - The app must be on its HOME screen. Sampling is hung off that
    screen's resume, so a run with Settings in front records nothing.
  - The fence must be SET, and the centre handed to this script must be
    the one the app captured. Simplest order: set a position here, press
    "Use my location" in the app, then run the walk.
  - The LAN field must NOT hold an address the emulator can reach. The
    arrival veto asks whether the bridge answers on a LAN address, and
    an emulator NATs through the host, so a bridge that is up on the
    house network means every arrival is correctly suppressed as
    "already home". Point the LAN field at an address nothing answers on
    once the device list has been fetched - the catalogue is cached, so
    the tile keeps its devices. The public field cannot be used for this
    instead: it is read-only and filled by enrolment.

    Worth doing BOTH ways round once. The suppressed run is not a
    failure, it is the veto working, and the trace says so in those
    words.

The crossing fires at the radius less the fix's own accuracy - the whole
error circle has to be inside the line before an arrival is declared.
Emulator fixes carry hAcc=5.0, so a 75 m fence announces at about 70 m,
which is close enough to the real thing to be useful and not a reason to
skip the walk.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time

METRES_PER_DEGREE_LATITUDE = 111_320.0


def adb_path(given: str | None) -> str:
    if given:
        return given
    found = shutil.which("adb") or shutil.which("adb.exe")
    if found:
        return found
    sdk = os.environ.get("ANDROID_HOME") or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Android", "Sdk"
    )
    for name in ("adb.exe", "adb"):
        candidate = os.path.join(sdk, "platform-tools", name)
        if os.path.exists(candidate):
            return candidate
    sys.exit("adb not found - pass --adb with its path")


def offset(latitude: float, longitude: float, metres: float, bearing: float):
    """A point `metres` from here along `bearing`, flat-earth.

    Good to centimetres at these distances, and the error that matters is
    in the fix rather than here - the same reasoning as Place.metresTo on
    the client, which uses haversine for the same scale.
    """
    radians = math.radians(bearing)
    north = metres * math.cos(radians)
    east = metres * math.sin(radians)
    moved_latitude = latitude + north / METRES_PER_DEGREE_LATITUDE
    scale = METRES_PER_DEGREE_LATITUDE * math.cos(math.radians(latitude))
    moved_longitude = longitude + east / scale
    return moved_latitude, moved_longitude


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--centre",
        required=True,
        help="lat,lon of the fence centre - the point the app captured",
    )
    parser.add_argument("--out", type=float, default=300.0, help="metres to walk out")
    parser.add_argument("--step", type=float, default=20.0, help="metres per fix")
    parser.add_argument(
        "--pause",
        type=float,
        default=2.0,
        help="seconds between fixes - the app samples every 3s",
    )
    parser.add_argument("--bearing", type=float, default=0.0, help="degrees, 0 = north")
    parser.add_argument("--radius", type=float, default=75.0, help="only for the commentary")
    parser.add_argument("--adb", help="path to adb")
    parser.add_argument(
        "--settle",
        type=float,
        default=8.0,
        help="seconds held at the far point, so 'outside' is believed before turning back",
    )
    args = parser.parse_args(argv)

    try:
        latitude, longitude = (float(part) for part in args.centre.split(","))
    except ValueError:
        return int(bool(sys.stderr.write("--centre wants lat,lon\n"))) or 2

    adb = adb_path(args.adb)

    def place(metres: float) -> None:
        moved_latitude, moved_longitude = offset(
            latitude, longitude, metres, args.bearing
        )
        # Longitude first. See the module note.
        result = subprocess.run(
            [adb, "emu", "geo", "fix", f"{moved_longitude:.6f}", f"{moved_latitude:.6f}"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            sys.exit(f"adb emu failed: {result.stdout.strip()} {result.stderr.strip()}")

    steps = int(args.out // args.step)
    outward = [index * args.step for index in range(steps + 1)]
    inward = list(reversed(outward))[1:]

    print(f"centre {latitude},{longitude}, fence {args.radius:.0f}m, bearing {args.bearing:.0f}")
    print("walking out - the fence should report leaving, silently")
    for metres in outward:
        place(metres)
        print(f"    {metres:6.0f} m out{'   <- crossing the line' if abs(metres - args.radius) < args.step / 2 else ''}")
        time.sleep(args.pause)

    print(f"holding at {args.out:.0f} m for {args.settle:.0f}s")
    time.sleep(args.settle)

    print("walking back in - the arrival should announce on the status line")
    for metres in inward:
        place(metres)
        print(f"    {metres:6.0f} m out{'   <- expect WELCOME HOME about here' if abs(metres - args.radius) < args.step / 2 else ''}")
        time.sleep(args.pause)

    print("at the centre. If nothing was said, the three conditions in the")
    print("header are where to look - the home screen, the fence, the LAN field.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
