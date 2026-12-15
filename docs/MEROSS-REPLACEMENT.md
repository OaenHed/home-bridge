# Replacing the Meross with the Pi's own GPIO

Written 2026-12-15, for a session that starts after the parts arrive.
Everything here was decided with the owner over 2026-12-14/15; the
hardware is ordered and the shopping lists are in `docs/gpio-parts-*.csv`.

---

## 1. Why, in one paragraph

The MSG100 takes a **state** — "the door should be open", "should be
closed" — and throws its relay only when that state is new to it. A door
already in motion has no state left to give it: the reed switch kills
`open:1` and the command that started it moving kills `open:0`. So a
closing door **cannot be stopped**, and the bridge recorded a stop that
never happened while the door ran to the floor. Three payload shapes were
tried against the real door and none moved it:

| sent | result |
|---|---|
| `open:0` alone | ignored — repeat of the last command |
| `open:1` alone | ignored — matches the reed switch |
| `open:1` then `open:0`, 125 ms apart | ignored — the first is discarded against the switch *without being recorded*, so the second is still a repeat |

The Meross app cannot stop it either, which puts it in the firmware. The
fix is to remove the module and close a contact ourselves.

**Do not re-litigate this.** It is settled by direct test. If a future
session finds itself theorising about Meross payloads, it has gone
wrong.

---

## 2. The hardware, as decided

```
                    GARAGE                      |        LAUNDRY ROOM
                                                |
  [bottom reed] --.                             |   Pi 5 (metal case)
   on the door    |                             |     |  ribbon out the
   NO, closes      >-- [Leviton 42777-1WA] --Cat5e----+  existing ~2in slot
   on magnet      |      junction box        (15ft)   |
                  |      (3 cables meet)              v
  [top reed] -----'                             |  [Leviton 42777-1WA]
   magnet on the shuttle,                       |    Vector 8029 perfboard
   switch on a rigid bracket                    |    AQY212GH in a DIP socket
   dropped ~10in from the                       |    2x20 socket header
   ceiling, BESIDE the                          |    4-way terminal (reeds)
   shuttle path, joist-anchored                 |    2-way terminal (dongle)
                                                |         |
                                                |         v
                                                |  [Meross dongle]
                                                |    wall-mounted, exposed,
                                                |    coin cell, doubles as
                                                |    a manual button
```

### Facts established by measurement, not assumption

- **Bottom reed is NO** — contact closed when the door is shut, open
  otherwise. Confirmed with the owner's Innova 3320 on the continuity
  range. Impedance irrelevant (beeper threshold, tens of ohms at most).
- **This is the fail-safe direction.** Broken wire, loose terminal, dead
  reed, magnet fallen off — all read as *not closed*. No wiring fault can
  report a door shut when it is open. **The entire safety argument of this
  project rests on this bit, and it must stay the authoritative one.**
- **Top reed is NC** (`B07H92R1S9`, Zerodis, 50–70 mm gap). Closed with
  no magnet, so the driver inverts that pin. Its failure direction is the
  *opposite* — a broken wire reads "fully open" — which is survivable only
  because it is never consulted about whether the door is shut.
- **The dongle is RF**, paired to the opener as a remote, self-powered by
  a coin cell. It is not wired to the powerhead; the press path is
  Security+ 2.0 over the air, which is why a bare dry contact on the wall
  terminals would not have worked and why ratgdo needs a serial variant.
  **The dongle already solves that and is already paired.** We only
  replace what presses it.
- **RF reaches from the laundry room.** Tested by the owner.
- **The opener stops and reverses immediately** from the wall button.
  Stated repeatedly, and it retires every artificial delay.
- **Power in the garage is NOT a constraint.** There is a double outlet on
  the ceiling above the head unit. Do not design around its absence — that
  was my invention and the owner corrected it twice.

### Mounting constraints found the hard way

- **Nothing may be mounted on the opener rail.** The shuttle wraps all
  four sides and travels the rail's full length when the limits are set.
  A bracket at the shuttle's resting position will be hit the day the
  limits are adjusted.
- So: bracket **beside** the shuttle path, switch facing its side face,
  magnet sliding *past* rather than *into* it. Extending the open limit
  then slides the magnet along, colliding with nothing.
- **Use the 50–70 mm gap for mechanical clearance**, not just alignment
  tolerance — stand off ~2 in from a vibrating assembly rather than
  creeping to within an inch.
- **Joist-anchored.** A 10 in drop is a lever arm and drywall anchors
  work loose.
- **Check the existing closed-door magnet's resting position when the
  door is open.** It is on the top of the door panel and ends up deep in
  the garage, possibly near the new switch. A stray magnet making the
  wrong switch reads as "fully open" at the wrong moment and is miserable
  to diagnose.
- Reed switches are **directional** and lose range near steel. The
  Zerodis bracket plus foam tape handles the standoff.
- **Find the made-zone by hand with the meter before drilling**, and set
  the door's resting position in the middle of it. Worth more than any
  spec sheet.

---

## 3. The software shape — and what NOT to build

### THE ONE THING TO GET RIGHT

**The GPIO hardware is a `DoorDevice` with `pulses = True`, behind the
existing `DoorController`.** It is a thin adapter: read one pin, pulse
another. Perhaps forty lines.

**Do not write a second `GarageDoor`.** I did exactly that on 2026-12-14
(`74443a3`, reverted in `fde3c5d`) — a parallel state machine, plus two
extractions that existed only to feed it — and every bit of that logic
was already in the tree and already passing. The owner caught it:

> We had this all figured out not long ago. The stop and reverse logic
> was all working and safe. We tore it out because the Meross device
> didn't support it, even though the underlying Chamberlain head does.

He was right. **Nothing was deleted.** `StopsAMovingDoor`,
`StartsAStoppedDoor`, the `STOPPED` position, the direction surviving a
stop, the reversal off it — all intact, all gated behind
`DoorDevice.pulses`, and exercised by six test files with `pulses=True`.
Flipping that flag on the simulated door (`133cac2`) brought the whole
thing back in one line.

### What to write

```
garagebridge/meross/…                       leave alone, then delete (§6)

garagebridge/gpio/                           NEW, and small
    gpio_door_device.py    DoorDevice. read() -> SensorReading,
                           request() -> pulse the photoMOS, pulses -> True
    gpio_door_driver.py    DeviceDriver: which BCM pins, pulse length,
                           and the sense of each reed
```

One class per file, named after the class — see `629e712`.

### The pins, and the boot hazard

The photorelay (`AQY212GH`) is **active high**: GPIO high → LED on →
contact closed. So the safe boot state is a pin that defaults to
**pull-down**, which on a Pi is **BCM 9–27**. BCM 16/20/21 are clean.
Add a 10 kΩ pull-down as well, so the contact is open through boot,
shutdown and any moment the pin is unconfigured.

**Prove it before the dongle is connected:** wire the board, reboot
twice, listen for nothing. Only then connect the dongle.

Reeds: switch to ground, pin pulled up, **made reads LOW**. The Pi's
internal ~50 kΩ pull-ups are fine over 15 ft with software debounce
(require a stable reading for ~50 ms). I earlier specified external
pull-ups sized for a 50 ft run; the run is 15.

Library: **gpiozero** on the lgpio backend (RPi.GPIO is dead on Pi 5).
Add to `requirements.txt`; `elevate-to-system.sh` rebuilds the venv.
Import it lazily inside the class so the tests still run on Windows.

### The second sensor

`SensorReading` carries one bit, `fully_closed`. The top reed is a
genuine enhancement and **a separate piece of work after the stop is
proven**: extend `SensorReading` with `fully_open`, then let
`DoorController` prefer observation over its travel timer. Do not
bundle it with the swap.

What it buys when it lands: a real `OPEN` position (arrival observed
rather than timed), direction observed from *which* switch the door
departed, obstruction-on-the-way-up made visible, and — the big one —
**outside presses become visible**, because the wall button, the remote
and the opener's own 15-minute overtime close all move a sensor.

---

## 4. Delays and guards — all of them suspect

- **The pulse spacing now belongs to the device** (2026-12-15), and is
  **zero for anything but an MSG100**. It was
  `DEFAULT_PULSE_SPACING_SECONDS = 1.5` on `DoorController`, applied to
  every door the bridge drove, and this entry already said its
  justification was weak: the incident behind it ("pressed again a
  second later and the opener ate it", 2026-11-23) was later attributed
  to the MSG100 dropping a repeat, not to the logic board.

  It did not wait for the real hardware to cost something. The owner
  stopped the door part way, pressed to close, and was refused — 1.456s
  after the stop, with 44ms of the window left, over a simulated dry
  contact that swallows nothing. *"Reversing shouldn't be blocked since
  the Chamberlain opener doesn't impose this restriction."*

  So it is asked of the device: `DoorDevice.pulse_spacing_seconds`,
  0.0 by default, `1.5` returned by `MerossLanDoorDevice` alone. The
  GPIO board inherits the default and needs no decision. See
  `test_spacing.py`, which now has a fixture per answer.
- **A stop is never refused** as of `dd23428`. Keep it that way — and
  note it is a separate carve-out from the above, still needed, because
  a module that *does* swallow repeats must not be able to refuse a
  stop.
- **`open_guard_seconds` is inert** and should be removed — from
  `DoorController`, from `GarageDoor.press`'s signature, and from the
  client that sends it on every press. It arms on one press (opening a
  shut door) and its stated purpose was the *close* that might follow;
  but the press after an opening is a stop, which is never refused, and
  the press after that re-arms the spacing from scratch. It never
  protected what it named. See
  `test_the_open_guard_no_longer_refuses_anything`.
- **`withheld_seconds` is gone** (`a610fb1`) and must not come back. It
  greyed the button for the module's reported 5 s door duration, which
  governed nothing — 5.057 s elapsed and the repeat was still dropped.

**The rule learned here:** do not ship a number that was specified rather
than measured, and never let one refuse a press. Two of them cost this
project an evening each.

---

## 5. Order of work

1. **Bench the board first.** Perfboard, DIP socket, photoMOS, terminal
   blocks. Reboot test with the dongle disconnected. Meter the ribbon's
   five conductors end to end — the rounded cable is a slit ribbon and
   can be nicked.
2. **`GpioDoorDevice` against the bench**, with the reeds simulated by a
   jumper to ground. The relay clicks nothing but reads on a meter.
3. **Driver + admin fields**, so a door can be added by the owner.
4. **Add it beside the Meross door**, both configured, and compare.
5. **Pull the cable**, mount the sensors, meter the run at the junction
   box while the meter is already in hand.
6. **Swap the dongle's two leads** from the MSG100's terminal block to
   the photoMOS.
7. **Delete the Meross path** once the wired door has run for a week.

---

## 6. What gets deleted at the end

The Meross path is "soon to be unused" by the owner's own description.
When it goes:

- `garagebridge/meross/` entire
- `DoorDevice.pulses` — with one kind of device left, the flag has no
  second answer
- `garagebridge/presses/` — `StopsAMovingDoor` et al. are shaped for a
  module that takes a state; a dry contact needs no ladder for the wire
  value, only for the opener's alternation
- `SimulatedDoorDevice`'s module behaviour (`_remembered`, the
  repeat window) — `SimulatedOpener`-style physics is all that remains
  useful
- `PressResult.UNREACHABLE_WHILE_MOVING`
- the diagnostic `digest` logging in `meross_lan_door_device.read`

**Do not delete any of it early.** The Meross is the fallback until the
wired door has been trusted for a week with real weather and a real car.

---

## 7. Standing constraints a new session must know

- **Never press, open or close the real door.** Never use `monkey`.
  `PressActivity` is a launcher entry that pulses on start.
- **Read the journal before saying what the door is doing.** Remembered
  state is a guess. `journalctl -u garagebridge`.
- **`sudo` on the Pi needs a password nobody here holds.** Anything
  needing root is handed to the owner as a command — including
  `elevate-to-system.sh`.
- **No VPN, ever, for anything.** Not Tailscale, not for clients, not for
  the dev machine. Raised once too often already.
- **Never run scripted in-place edits on config files.** Hand over an
  editor command.
- **Deploy** is two steps:
  `GARAGE_PI_KEY=~/.ssh/bridge_ed25519 tools/deploy-to-pi.sh pi@192.168.1.126`
  then the owner runs `sudo bash ~/garagebridge/deploy/elevate-to-system.sh`.
  The elevate summary prints `code : <revision>` — **check it matches
  before interpreting any test.** A test against a stale build has cost a
  whole round trip before.
