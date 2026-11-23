# Running the app on an Android Automotive emulator

Verified working 2026-11-15. The whole loop — app, bridge, door state — runs
on one laptop with no car and no Pi.

## One-time setup

```bash
# Packages. NOTE: sdkmanager chokes on semicolons from Git Bash ("Package not
# found"), so always use --package_file with one package per line.
printf 'emulator\nsystem-images;android-35-ext15;android-automotive;x86_64\n' > pkgs.txt
sdkmanager --package_file=pkgs.txt

avdmanager create avd -n aaos35 \
    -k "system-images;android-35-ext15;android-automotive;x86_64" \
    -d automotive_1080p_landscape
```

## A Polestar-4-shaped AVD

The generic `automotive_1080p_landscape` profile is not the car. The Polestar
4's centre display is 15.4", **1920x1200**, landscape — about 147 ppi, so
160dpi. Build an AVD that matches:

```bash
avdmanager create avd -n polestar4     -k "system-images;android-35-ext15;android-automotive;x86_64"     -d automotive_1080p_landscape
```

then edit `~/.android/avd/polestar4.avd/config.ini`:

```ini
hw.lcd.width=1920
hw.lcd.height=1200
hw.lcd.density=160
```

Confirm with `adb shell wm size` and `adb shell wm density`.

**What this does and does not simulate.** It faithfully reproduces the app —
layout, colours, type sizes, touch-target sizes — at the exact pixel geometry
of the car, which is the part that matters for deciding whether a control is
reachable at a glance. It does **not** reproduce Polestar's own interface:
their launcher, status bar, app grid and theming are proprietary and are not
published as a system image. The surrounding shell here is stock AOSP car UI.
So this is the right tool for getting used to *your app*, not for getting
used to *the car*.

## Each time

Boot headless — screenshots come over adb, so no window is needed:

```bash
emulator -avd aaos35 -no-window -no-audio -no-boot-anim -no-snapshot \
    -gpu swiftshader_indirect
```

Boots in about 30-40 seconds with WHPX acceleration (`emulator -accel-check`).

**To click around it yourself, just drop `-no-window`:**

```bash
emulator -avd polestar4 -no-audio -no-boot-anim -gpu swiftshader_indirect
```

That gives a real head-unit window you can drive with the mouse. Everything
below still works; adb does not care whether there is a window.

Point the app at the host machine and rebuild. **`10.0.2.2` is how the AVD
reaches the host's loopback** — the bridge can stay bound to 127.0.0.1:

```properties
# car/bridge.properties
bridge.baseUrl=http://10.0.2.2:8420
bridge.token=<token from bridge/config.toml>
```

```bash
cd bridge && python -m garagebridge run --config config.toml &
cd car && ./gradlew :app:assembleCarDebug
adb install -r app/build/outputs/apk/car/debug/app-car-debug.apk
adb shell am start -n com.bradallan.garagedoor/.ui.MainActivity
```

## Screenshots

AAOS has **two** displays, so `screencap` needs an explicit id or it writes a
warning into the PNG stream and corrupts it. Get the id from SurfaceFlinger:

```bash
adb shell dumpsys SurfaceFlinger --display-id      # EMU_display_0 is the centre screen
MSYS_NO_PATHCONV=1 adb shell screencap -d <id> -p /sdcard/shot.png
adb pull /sdcard/shot.png
```

`MSYS_NO_PATHCONV=1` is required under Git Bash, which otherwise rewrites
`/sdcard/...` into `C:/Program Files/Git/sdcard/...`.

## What it looked like

One button, because the hardware has one button. Its text is whatever the
bridge says a press will do.

| State | Headline | Button |
|---|---|---|
| ![closed](screenshots/aaos-closed.png) | "Closed" | green **Open** |
| ![opening](screenshots/aaos-opening.png) | "Opening..." amber | red **Stop** |
| ![stopped](screenshots/aaos-stopped.png) | "Stopped partway" **green** | amber **Close** |
| ![obstructed](screenshots/aaos-obstructed.png) | "Close did not complete" **red** | neutral **Press** |
| ![offline](screenshots/aaos-offline.png) | "Can't reach the garage" red | disabled |

The button label and colour both come from the bridge's `nextAction`. The car
picks the glyph and the palette entry; it never decides what the press does.

**Green vs red for a halted door is the meaningful distinction.** A stop the
driver asked for is a command, not a fault, so it reads green. A close that
never landed - something was in the way - reads red, and the button drops to
a neutral "Press" because nothing can tell a stop from an obstruction
reversal, so no direction is promised.

Layout is capped at `CONTENT_MAX_WIDTH` (900dp) and centred rather than
filling the full 1920dp, with a 260dp-tall button — taller matters more than
wider for a control pressed without looking.

## Seeing the home-view widget

The AAOS emulator's launcher will not host an App Widget, so there is a
debug-only preview that mocks the Polestar 4 home view - map left, four
tiles right - with the real widget RemoteViews in the **upper right
quadrant**, where the Shortcuts widget sits by default:

```bash
adb shell am start -n com.bradallan.garagedoor/.debugtools.WidgetPreviewActivity
```

![home view widget](screenshots/home-view-widget.png)

It renders through `GarageTile`, the same class the live widget uses, so the
preview cannot drift from what the car will draw. Only the click wiring
differs: the real widget dispatches a PendingIntent to its provider, while
the preview wires the button directly, having no AppWidget host to route
through.

## The phone build

The same code, same bridge, same wall-button model - only the sizing and the
form factor differ. Build and run it on a phone AVD:

```bash
cd car
./gradlew :app:assemblePhoneDebug
adb install -r app/build/outputs/apk/phone/debug/app-phone-debug.apk
```

Sizing switches on screen width (`COMPACT_WIDTH_DP = 600`): a phone gets a
150dp button and 32sp headline, the car 260dp and 44sp. A control pressed
deliberately in the hand is not the same problem as one pressed without
looking at 60km/h.

![phone app](screenshots/phone-app.png)

### The widget is better on a phone than in the car

Phone launchers are real AppWidget hosts, so the tile genuinely works there.
The app offers **Add to home screen**, which calls
`AppWidgetManager.requestPinAppWidget` - shown only where
`isRequestPinAppWidgetSupported` is true, so the car does not display a
button that would do nothing.

![phone widget](screenshots/phone-widget.png)

Verified: the tile shows live state from the bridge, the glyph turns orange
when the door is not closed, and tapping it pulses the door - `Stopped
partway -> Opening...` with the tile following the travel.

### Naming

The app is **Home** with a house badge: it is a section that will grow to
hold a door lock and a doorbell camera. The widget and the one-tap launcher
entry are **Garage** with the garage glyph, because they act on that device
specifically.

### Reaching the bridge from a family phone

`bridge.baseUrl` takes a comma-separated list, tried in order, and the app
remembers which one answered:

```properties
bridge.baseUrl=http://192.168.1.126:8420,http://100.64.0.5:8420
```

LAN first so a phone on the home wifi needs no VPN - which matters for
family handsets - and the tailnet address second for whoever is away and
has Tailscale. A 401 deliberately does NOT trigger failover: a bad token is
bad everywhere.
