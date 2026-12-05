# Garage Door Opener — Polestar 4

Opens and closes a Chamberlain garage door from the Polestar 4's own screen.

## Why it is built this way

**myQ is not an option.** Chamberlain shut off all third-party API access in
November 2023 and has publicly committed to keeping it shut. Only Google and
Amazon are whitelisted. There is no official API, and the unofficial ones are
actively blocked. The myQ app keeps working; nothing else can rely on it.

**The MSG100 sidesteps myQ entirely.** The opener's yellow learn button means
Security+ 2.0, and those openers still expose dry-contact wall-button
terminals. The MSG100 bridges those terminals — it is electrically a finger
pressing the wall button — and its contact sensor reports whether the door is
fully closed. That sensor is what makes a real "Close" button possible instead
of a blind toggle.

**The Polestar 4 has no Android Auto.** It runs Android Automotive OS with
Google built-in, and supports wireless CarPlay only. So this cannot be a phone
app projected onto the screen: it is a native app installed on the car.

**The car cannot reach the MSG100 directly.** The Meross local protocol is
LAN-only. So a small bridge runs on the Pi, speaks Meross on the LAN, and
offers the car a tiny authenticated HTTP API over a private tunnel.

    Polestar 4  ──tunnel──▶  Pi (garagebridge)  ──LAN──▶  MSG100  ──▶  opener

## Layout

    bridge/     Python service that runs on the Raspberry Pi
    car/        Android app - phone and car flavours share all the code
    tools/      deployment and diagnostic scripts
    docs/       ROLLOUT.md - bring this up one rung at a time

**Start with [docs/ROLLOUT.md](docs/ROLLOUT.md).** It walks from "the bridge
runs on the Pi" to "it works in the car" in four steps, each changing exactly
one variable, so a failure always has one obvious cause.

## One bridge, any number of things

The bridge is not a garage door service. It is a service that answers for
**devices**, of which a garage door is the only kind that exists yet - a
door lock and a doorbell camera are the ones coming. Three rungs, each
knowing strictly less than the one below it:

    iot.py          IoTDevice    anything at all: an id, a name, a kind,
                                 and a description it writes itself.
    garagedoor.py   GarageDoor   one family's vocabulary: press, read.
    device.py       DoorDevice   one piece of hardware - read the switch,
                                 throw the relay. Meross implements this.

So the brand lives at the bottom rung and nothing above it knows the word
Meross. `controller.py` is the implementation of `GarageDoor` for an opener
whose position has to be *inferred* from one reed switch and a stopwatch;
an opener that reports its own position implements `GarageDoor` directly
and inherits none of that. `catalogue.py` holds whatever was configured,
and `service.py` is the only file in the program that names a concrete
anything.

Two kinds of door exist today, and both are devices rather than modes:

| Opener section | What it is |
|----------------|------------|
| `[door.meross]` | an MSG100 on the LAN, wired to the opener |
| `[door.simulated]` | `SimulatedDoor` — a whole door with nothing behind it |

Every `[[door]]` needs exactly one of them, and a door with neither is
refused rather than assumed. That is deliberate: simulation used to be a
`simulate = true` flag *on* a door, so the only way to get a fake was to
tell the real door it was pretend. A simulated door says so in what it
reports, and several of them can run side by side with the real one.

Two shapes of HTTP path follow from it:

| Path | Knows about |
|------|-------------|
| `GET /api/devices` | nothing. Each device describes itself, in its own vocabulary |
| `GET /api/door/{id}`, `POST /api/door/{id}/press` | doors. A press is a door's verb |

A camera will get its own paths rather than a press it would have to
refuse, and asking a camera to press is answered `409` - the device exists,
it just is not that kind of thing.

## It is a wall button, not an app with opinions

The MSG100 bridges the opener's wall-button terminals, so the only act any
of us can perform - app, remote, or a person in the garage - is **one
pulse**. The opener alone decides what that pulse means:

| State | A press does | Result |
|-------|--------------|--------|
| Closed | opens | Opening |
| Opening | **stops** | Stopped partway |
| Open | closes | Closing |
| Closing | **stops** | Stopped partway |
| Stopped | reverses last direction | Opening or Closing |

So there is one endpoint per door, `POST /api/door/{id}/press`, and one
on-screen button each.
Separate open and close commands would imply an intent the hardware cannot
be given, and anything that does not behave like the wall button just
introduces confusion.

The button never refuses. There is no "already open", no "busy", no
confirmation - the button screwed to the garage wall has none of those, and
neither does this.

### What the bridge actually knows

`bridge/garagebridge/controller.py` is the only place state is decided.

The reed switch reports **one bit**: fully closed, or not. CLOSED is the
only position ever directly observed. Opening, Open, Closing and Stopped are
all inference from presses we issued plus a travel timer, so:

* Use the remote or the wall button and our inference silently drifts. The
  bridge degrades honestly to "Not closed" rather than guessing confidently.
* A close that never lands could be a stop *or* an obstruction reversal, and
  nothing observable tells them apart. The bridge reports "Close did not
  complete" and makes **no prediction** about the next press.

The button's label is what a press will *do* - Open, Stop, Close, or just
"Press" when we genuinely do not know. The car renders that verbatim and
chooses only the glyph and colour from its own palette. One fact, one owner,
so the headline and the button cannot contradict each other.

### The MSG100 quirk this is built around

Its API takes an *intent* - `{"open": 0|1}` - not a pulse, and it fires the
relay only when that intent disagrees with its own reed switch. Ask it to
open a door the switch calls not-closed and nothing happens at all.

So to guarantee a pulse the bridge sends the intent that **contradicts the
sensor**: `open` when it reads closed, `close` when it reads anything else -
including when what we actually want is a stop. Unverified against real
hardware; it is the first thing to check when the MSG100 arrives.

## Setting up the bridge on the Pi

One command from this repo, idempotent, no root needed on the Pi:

```bash
tools/deploy-to-pi.sh pi@192.168.1.126 --lan
```

It ships `bridge/`, builds a venv, generates an API token (preserving any
existing one), installs a systemd **user** service, enables lingering so it
survives logout, and health-checks the result.

It installs into `~/garagebridge` and runs as a user service rather than a
hardened system account under `/opt`, because `sudo` on this Pi needs a
password. `bridge/deploy/garagebridge.service` holds the system-wide variant
for when that changes; `garagebridge.user.service` is what actually runs.

Useful afterwards:

```bash
ssh -i ~/.ssh/bridge_ed25519 pi@192.168.1.126
systemctl --user status garagebridge
journalctl --user -u garagebridge -f
```

A fresh install ships one door with a `[door.simulated]` section and no
hardware, so the whole stack runs before the MSG100 exists. There is no
"simulation mode" to turn off: the real door is a **separate** `[[door]]`
entry you add, and the fake can stay where it is afterwards — a simulated
door beside the live one is how a client change gets tried without the
garage moving.

Check a config before restarting anything on it:

```bash
python -m garagebridge check-config --config config.toml
```

It says which door is real, and refuses a file the bridge would reject —
which the deploy scripts ask for automatically, before they restart.

## When the MSG100 arrives

1. Wire it to the opener's wall-button terminals and mount the sensor.
   Pair it in the Meross app first — pairing is cloud-only, control is not.
2. Give it a **DHCP reservation** on the router, or set `device_mac` and let
   the bridge re-find it when the lease moves.
3. `python -m garagebridge fetch-key --region us` (needs `pip install
   meross-iot`; used once, then never again). Add a `[[door]]` of its own
   with the key, the uuid and the LAN address in its `[door.meross]`
   section. Nothing about the simulated door changes.
4. Time a full open with a stopwatch and set `open_seconds` slightly short
   of it — see the notes in `config.example.toml` for why short rather than
   long.
5. Verify `channel`. The MSG100 drives door channel 0 on firmware 7.1.1; if
   the state read fails, the error names this setting — that is the one to
   change.

Steps 3 and 5 are the parts that could not be tested without the hardware.
The Meross local protocol is community-derived and stable, but it is not a
contract Meross owes anyone.

## Getting the car to the Pi

The car is on the internet, the Pi is behind your router. **Do not port
forward** — this endpoint opens your garage.

Tailscale is the simplest: install it on the Pi, install it on the car
(sideloaded like the app below), and point `bridge.baseUrl` at the Pi's
tailnet name. A Cloudflare Tunnel also works and avoids sideloading a second
app, at the cost of exposing a public hostname that the bearer token is then
solely responsible for defending.

Raspberry Pi Connect is not an option here — it is remote shell and desktop,
not a port tunnel.

## Building and installing the car app

Toolchain is installed and the wrapper is generated. Verified building on
2026-11-15 with Temurin JDK 17.0.21, Android SDK platform 35, build-tools
35.0.0 and Gradle 8.9.

There are two flavours, sharing all code and differing only in whether
automotive hardware is demanded:

* `phoneDebug` — installs on any Android phone. This is the rehearsal.
* `carDebug` — requires automotive hardware, so it installs on the Polestar
  and nothing else.

```bash
cd car
cp bridge.properties.example bridge.properties   # baseUrl + token
./gradlew :app:assemblePhoneDebug :app:assembleCarDebug
./gradlew :app:testPhoneDebugUnitTest
```

Confirm what actually landed in an APK with `aapt2 dump xmltree`, not by
grepping the merged manifest — the latter gives false negatives:

```bash
aapt2 dump xmltree --file AndroidManifest.xml     app/build/outputs/apk/car/debug/app-car-debug.apk | grep -A3 uses-feature
```

The car APK must show `android.hardware.type.automotive` with
`required=true`; the phone APK must show no `uses-feature` at all.

Enable developer mode on the car: Settings → About → tap the build number
seven times, then turn on wireless debugging and note the pairing code.

```bash
adb pair <car-ip>:<pair-port>
adb connect <car-ip>:<port>
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

The manifest declares `distractionOptimized=true`, which is what stops AAOS
from hiding the app behind a "not available while driving" overlay.

## Tests

```bash
cd bridge && python -m pytest                    # 23 tests, no hardware needed
cd car    && ./gradlew :app:testPhoneDebugUnitTest
```

Against a running bridge, use the admin page at `http://<pi>:8420/admin`
(house network only) or the app. The command-line client that used to live
in `tools/` was removed once enrolment existed: it held the shared token,
which is now revoked, and the app does everything it did.

## Safety note

A remote close through the wall-button terminals does not trigger the
opener's warning beeper the way a myQ-initiated close does — it behaves like
someone pressing the wall button. The door's own safety sensors still reverse
it on an obstruction, and the bridge reports that reversal rather than
claiming success, but do not close the door from the road without knowing
what is under it.
