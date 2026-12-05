# Rollout — one new variable at a time

> **Note, 2026-11-23:** `garagectl` is gone. It was a command-line client
> that held the shared API token, and that token was revoked once per-device
> enrolment existed. Everything below that invokes it is historical - use the
> admin page at `http://<pi>:8420/admin` (house network only) or the app.

Each rung changes exactly one thing from the rung below it. When something
breaks you already know what caused it, because only one thing moved.

| Rung | What is newly under test | Client | Network | |
|------|--------------------------|--------|---------|---|
| 0 | The bridge process itself | none | none | ✅ |
| 1 | Pi reachable, token, state machine | `garagectl` on Windows | home LAN, http | ✅ |
| 2 | The tunnel | `garagectl` on Windows | Tailscale, https | |
| 3 | The app's UI and networking code | Android phone | cellular, https | |
| 4 | Sideloading and AAOS behaviour | Polestar 4 | car's own data | |

Rungs 1 and 2 use the same client on purpose. If rung 2 fails, the app is not
involved and cannot be the cause.

All four rungs run against a door with a `[door.simulated]` section and no
hardware behind it. Nothing physical moves, so you can hammer Open and Close
as hard as you like. The real door is a separate `[[door]]` entry, added when
the opener is wired in — there is no mode to switch the garage into or out
of.

---

## Rung 0 — the bridge runs on the Pi  ✅ DONE 2026-11-14

The Pi is `homecontrol`, a Raspberry Pi 5 on Debian 13, user `pi`,
at `192.168.1.126`.

It runs as a **system daemon**: a dedicated `garagebridge` account with
`nologin`, code in `/opt/garagebridge` (0750), config at 0600, starting at
boot with nobody logged in.

Deploying is two steps, because `sudo` on this Pi needs a password that
tooling here does not have. From this repo:

```bash
tools/deploy-to-pi.sh pi@192.168.1.126 --lan     # stages the code
```

then on the Pi:

```bash
sudo bash ~/garagebridge/deploy/elevate-to-system.sh   # installs and restarts
```

Both are idempotent. The elevation script preserves the existing API token
and bind address unless told otherwise (`--rotate-token`, `--lan`,
`--localhost`), because changing the token breaks every client that has it
baked in.

**Checkpoint, observed:**

```
    active    : active        runs as : garagebridge
    enabled   : enabled       pid owner: garagebridge
    user unit : removed       listeners on 8420: exactly 1
    /opt/garagebridge drwxr-x---   config.toml -rw-------
```

Journal logging verified working — `RestrictAddressFamilies` must include
`AF_UNIX` or the service logs nothing while appearing healthy.

---

## Rung 1 — drive it from Windows over the LAN  ✅ DONE

Re-verified 2026-11-19 against the wall-button build on the Pi.

> **`garagectl` runs on the LAPTOP, not on the Pi.** It is a client that
> talks to the bridge over the network; the Pi has no copy of it and no
> `tools/` directory. Running these on the Pi gives
> `bash: :GARAGE_URL=...` and `can't open file 'toolsgaragectl.py'`, because
> bash does not understand PowerShell's `$env:` syntax and eats the
> backslash in `tools\garagectl.py`.

**PowerShell** (Windows laptop, from the repo root):

```powershell
$env:GARAGE_URL   = "http://192.168.1.126:8420"
$env:GARAGE_TOKEN = "<token from the Pi>"
python tools\garagectl.py status
python tools\garagectl.py press
```

**bash / Git Bash** (same laptop):

```bash
export GARAGE_URL=http://192.168.1.126:8420
export GARAGE_TOKEN=<token from the Pi>
python tools/garagectl.py status
python tools/garagectl.py press
```

**Checkpoints, all observed against the real Pi:**

| Command | Result | Exit |
|---|---|---|
| `status` | `Closed \| press -> Open` | 0 |
| `press` | `Opening... \| press -> Stop` | 0 |
| `press` *mid-travel* | `Stopped partway \| press -> Close` | 0 |
| `press` | `Closing... \| press -> Stop` | 0 |
| after travel | `Closed \| press -> Open` | 0 |
| `POST /api/door/open` | `404` — old endpoint gone | — |
| wrong token | `REFUSED` | 1 |
| wrong port | `UNREACHABLE` | 2 |

---

## Rung 2 — same client, through the tunnel

Split in two because the pieces have different constraints.

### 2a — the Pi side (legitimate, do it any time)

Tailscale on your own Pi, on your own network, under your own Raspberry Pi /
Tailscale account. Nothing about this touches the work laptop.

In the Pi Connect **console** (paste works there):

```bash
curl -fsSL https://tailscale.com/install.sh | sh     # prompts for the sudo password
sudo tailscale up --qr                               # scan the QR or open the URL, sign in
```

`tailscale up` blocks until you authenticate in a browser (any device). First
sign-in creates a free personal tailnet. Then:

```bash
tailscale ip -4        # the Pi's permanent 100.x.y.z address - works from anywhere
tailscale status
```

The bridge is already bound to 0.0.0.0, so once Tailscale is up it is
reachable at `http://<100.x.y.z>:8420` over the encrypted WireGuard tunnel —
no cert needed, the tunnel itself is the encryption.

### 2b — a client, from outside the house

The work laptop CANNOT be that client: Veeva's Cisco Umbrella blocks Tailscale
and that policy is not ours to route around (see
no-personal-tunnel-on-work-laptop). Use a **personal device** instead — a
phone or a personal laptop — which is a truer rehearsal for rungs 3-4 anyway.

Install Tailscale there, sign into the same tailnet, then:

```bash
# from the personal device, on cellular / off the home LAN:
curl -H "Authorization: Bearer <token>" http://<pi-100-address>:8420/api/door
```

**Checkpoint:** door state comes back from outside the home network.

### 2c — later nicety: real HTTPS and localhost-only

Once a client works, tighten it: enable HTTPS certs in the Tailscale admin
console, then on the Pi

```bash
sudo tailscale serve --bg 8420          # https://<pi>.<tailnet>.ts.net -> localhost:8420
```

and move `bind_host` back to `127.0.0.1` (redeploy, or edit config + restart).
The bridge is then reachable ONLY through the tunnel, with a real certificate,
and nothing needs a cleartext exemption.

**Checkpoint:** stop Tailscale on the client — the request must fail. That
proves the bridge is not exposed any other way.

---

## Rung 3 — the Android phone

Same code as the car will run. Only the form factor differs.

```bash
cd car
cp bridge.properties.example bridge.properties
#   bridge.baseUrl=https://<pi>.<tailnet>.ts.net
#   bridge.token=<the token>

./gradlew :app:assemblePhoneDebug
adb install -r app/build/outputs/apk/phone/debug/app-phone-debug.apk
```

Install Tailscale on the phone and sign in to the same tailnet.

**Checkpoint:** turn the phone's Wi-Fi *off*. On cellular, the app still shows
the door state and both buttons behave. That is the real test — it proves the
path works from outside your house, which is the only way the car will ever
use it.

**Checkpoint:** stop the bridge on the Pi. The app shows the error text rather
than a spinner or a crash.

Run the unit tests here too:

```bash
./gradlew :app:testPhoneDebugUnitTest
```

---

## Rung 4 — the Polestar 4

Only now does anything car-specific get tested.

Enable developer mode: Settings → About → tap the build number seven times.
Then turn on wireless debugging and note the pairing code.

```bash
adb pair <car-ip>:<pair-port>
adb connect <car-ip>:<port>

cd car
./gradlew :app:assembleCarDebug
adb install -r app/build/outputs/apk/car/debug/app-car-debug.apk
```

Tailscale needs to be on the car too — sideload it the same way and sign in.

**Checkpoint:** the app appears in the car's launcher and shows door state.

**Checkpoint:** it stays usable while the car is moving. If it is replaced by
a "not available while driving" overlay, the `distractionOptimized` metadata
did not survive the merge — check the merged manifest in
`app/build/intermediates/merged_manifests/carDebug/`.

The two car-specific risks are both here and nowhere else: whether Polestar's
build lets you sideload at all, and whether the distraction metadata is
honoured.

---

## When the MSG100 arrives

Add a `[[door]]` for it with its own `[door.meross]` section, run
`python -m garagebridge check-config` to see it listed as real, and **go back
to rung 1**. The simulated door can stay exactly where it is; the new entry
is what the hardware tests are run against.

The hardware is at the very bottom of the stack, so test it with the simplest
client that exists. Do not debug an unverified Meross protocol through a car
screen.

```powershell
python tools\garagectl.py status      # does the sensor read at all?
python tools\garagectl.py open        # does the door actually move?
python tools\garagectl.py watch       # does it land in 'Open', not 'stalled'?
```

`watch` is how you time the door: start it, press Open, and read off how long
`Opening...` should last. Set that door's `open_seconds` slightly SHORT of
it: guessing short means a press stops a door that is still moving, guessing
long means a press meant to stop it closes it instead.
