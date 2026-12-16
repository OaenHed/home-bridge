# Geofencing: what it is for, and what it refuses to be

_Decided 2026-12-06, and the numbers below were measured the same day
rather than assumed - see "What the walk said"._

## The decision that shapes everything: offer, do not act

Arriving home **offers** the action. It does not take it.

The case for acting is real and was argued: the bridge reads the sensor
before every press, so an automatic "open" that arrives at an open door
does nothing at all. That is true, and it is the wrong reassurance. The
condition prevents a REDUNDANT action, not an UNWANTED one, and every
hazard here is of the second kind:

- A fence large enough to be usable - 100 m, because that is what the
  accuracy allows - can cover a road driven past without stopping.
- The door opens because a DEVICE arrived, not because a person decided.
  Whoever holds the phone opens the house.
- Android's geofence transitions are ~2 minutes late by default.
  Tightened, they cost battery; left alone, you stand at the door
  waiting for the thing meant to save you the wait.

Offering costs none of that and keeps most of the value: the app knows
you are home, the right door is in front of you, and one press opens it.
A false trigger costs a glance.

## Two products, not one

| | Trigger | Permission | Play | Latency |
|---|---|---|---|---|
| Car, app open | sampled while in use | `ACCESS_FINE_LOCATION` | nothing | one sample, 3 s |
| Phone, app shut | `GeofencingClient` | `ACCESS_BACKGROUND_LOCATION` | disclosure, form, review | best-effort, minutes |

**Built the first**, shipped 2026-12-06.

**The second is refused, and on the latency rather than the
paperwork.** `setNotificationResponsiveness` is documented as
best-effort - asking for zero "doesn't necessarily mean you will be
notified right away" - and the platform batches transition computation
to save power, worse again under Doze. In a moving car with navigation
already holding a location client it is often quick; it cannot be
relied on. A door offer that lands after you have parked, walked up and
opened the door by hand is not a late feature, it is a wrong one, and
it would be bought with a permission, a declaration and a review.

**The foreground service is refused too, and this one is settled.** It
is the only mechanism that can be immediate, it needs no background
permission and no Play paperwork, and it dies on a single constraint:
**it cannot be armed automatically.**

Android 12's foreground-service launch restrictions allow a short list
of triggers - boot completed, an exact alarm, a high-priority FCM
message, a widget tap, a notification action, a geofence or
activity-recognition transition - and a connectivity change is not one
of them. So "the house wifi dropped, start watching" is precisely the
pattern the restriction exists to prevent. The best available shape was
a `registerNetworkCallback` PendingIntent posting "Left home - watch me
back?" with an action to tap, because a notification action IS exempt.

One tap, on a prompt nobody has to remember, is still a tap. A feature
that has to be armed before every journey is a nuisance rather than a
convenience, and the owner's call was to drop it rather than ship
something that asks to be remembered.

For the record, since the design work was done: the stop rules were
going to be arrival, parked elsewhere (within ~100 m of one spot for 10
minutes, that spot not being home) and a 90-minute backstop - whichever
came first. Note that "too far away" is deliberately NOT a distance: a
five-kilometre commute never trips a distance threshold, so the service
would run all day, which is the failure the rule was for.

Using the slow Geofencing API to ARM rather than to detect arrival
would have been elegant - latency is irrelevant when you are leaving
for hours, and a geofence transition is FGS-exempt - but registering a
geofence that fires while the app is shut needs
`ACCESS_BACKGROUND_LOCATION`, which drags the declaration and the video
review back in for a convenience.

### When to revisit: the door lock

Latency is not a property of the API alone. What it costs is
**latency times approach speed**, and that is a property of the DEVICE:

| Approaching | Speed | 2 minutes is |
|---|---|---|
| Car, garage door | 50 km/h | 1.7 km - hopeless |
| On foot, door lock | 5 km/h | 170 m - affordable |

So the second sizing rule, beside "bigger than the wifi":

**radius > latency x speed, plus however much warning you want.**

For a walker that means roughly 170 m of fence spent on the delay
before any of it is useful, so about **250 m** buys a minute of warning
at the door and comfortably clears the wifi as well. A 75 m fence does
not work for a pedestrian on the slow trigger at all - the event
arrives after they have reached the door - and that is the trap this
table exists to prevent, because 75 m is the figure already written
down for the garage.

Which makes the garage and the lock genuinely different products rather
than one with two radii, and it is why the radius belongs to the device.
It does NOT make the paperwork go away: a fence firing while the app is
shut still needs `ACCESS_BACKGROUND_LOCATION`, the declaration and the
video review. That is the price to weigh when the lock is real, and
nothing above should be re-litigated then - only this.

It also degrades the right way. The offer is an offer, so a transition
that arrives four minutes late because the phone was dozing is a
notification nobody needs rather than a door that opens at the wrong
time.

## What the walk said

One walk, out to 55 m and back, 137 fixes, on a Pixel 10:

| | |
|---|---|
| GPS accuracy, median | **4 m** |
| GPS accuracy, worst (after the first fix) | 12 m |
| Accuracy within 15 m of the house | median 7 m, worst 12 m |
| Time to the first fix inside 10 m | 5 s |
| House wifi lost, walking out | **35 m** |
| House wifi regained, walking in | **40 m** |
| Times the wifi changed its mind without settling | 3 |

Better than the general figures warned - a suburban drive with sky over
it, not a canyon between two buildings. The first callback of all was a
cached network fix good to 100 m, which is why the origin waits for
something better.

**The rule that falls out of it: the fence must be bigger than the
wifi.** The veto says "an arrival only counts if the bridge was
unreachable beforehand", so if the fence is crossed INSIDE the wifi
footprint, the phone has already rejoined the network and the veto eats
the arrival it was meant to protect. Here wifi reaches 35-40 m, so:

- 30 m fence: arrival declared at ~26 m, wifi back at 40 m. **Broken** -
  every arrival vetoed.
- 50 m fence: arrival at ~46 m, wifi at 40 m. Works, with 6 m in hand.
- **75 m fence: arrival at ~71 m, 31 m in hand.** Settled on, and for
  a better reason than the margin: 75 m is where the car turns onto the
  street on the normal approach. The fence matches a decision point in
  the drive rather than a number that merely clears the error bars, so
  the announcement arrives when somebody is already thinking about
  getting home.

Arrival therefore fires while the phone is still on mobile data and
~30 m from rejoining the house network - which is the right order. The
offer is waiting before the car has finished turning in.

One consequence of picking the turn onto the street: an approach from
the other direction crosses 75 m somewhere else entirely, and driving
PAST the house on the way elsewhere crosses it too. Both produce an
offer nobody asked for, which costs a glance - the whole reason this
offers rather than acts.

Unmeasured: anything past 55 m. The drive-in survey should go further
out to confirm GPS holds at 4-5 m there, which it almost certainly does.

## More than one network at one house

The veto asks "does the bridge answer", never "which SSID is this" -
and that distinction is what makes it survivable. Reading an SSID would
need the very location permission this was meant to avoid, and it would
answer the wrong question anyway: what matters is whether the Pi is
reachable, not what the network is called.

But a house can have two networks - an ISP router and a mesh, a guest
SSID, a subnet that only reaches upstairs - and the bridge has a
different address on each. Whichever one the phone happens to join, one
of those addresses should work.

So the LAN field holds a LIST. It always could: BridgeClient splits it
on commas, tries each in order and remembers which answered. What was
missing was a way to grow it without typing commas into a box on a
car's keyboard, so finding a bridge now ADDS its address rather than
replacing what was there, newest first - the one just found is on the
network this device is on now.

Which way the failure falls, if the phone joins a network that cannot
reach the Pi at all: every address fails, the app concludes "away", and
the veto permits an arrival it might otherwise have suppressed. For an
OFFER that is harmless - no fence is being crossed by a phone sitting
in its owner's kitchen on the wrong SSID. It would not be harmless for
something that acted, which is one more reason it does not.

## The model

A fence belongs to the base class, as every device has one. What a
crossing MEANS belongs to the instance.

Built, as of 2026-12-06, in these pieces:

| | |
|---|---|
| `Place` | a coordinate and the distance to another one |
| `Fence` / `Crossing` | the geometry, with the accuracy as part of the test |
| `Geofence` | the stored half: a centre, a radius, what being outside means |
| `PlaceSetting` | "Use my location", which waits for a fix worth keeping |
| `Presence` | does the bridge answer on a LAN address - shared with the survey |
| `Homeward` | one device: its fence, the veto, and its chosen response |
| `Homecoming` | samples while the app is open and feeds every watch |
| `Arrival` | what a crossing does. `Announce` or `Event`, chosen by the device |

**Shipped, foreground only.** `ACCESS_FINE_LOCATION` is in the main
manifest as of 2026-12-06, so the published app asks for it when
somebody sets a fence. That cost less than this note once implied:
Play's Permissions declaration and its video review are triggered by
`ACCESS_BACKGROUND_LOCATION`, not by foreground location, and the Data
safety answers stay "no location collected or shared" because a fix is
compared with a stored coordinate on the device and discarded.
docs/PRIVACY.md says that in the words a user reads.

The walk recorder is now gated on `BuildConfig.DEBUG` as well. Until
this version "may we ask for location" and "is this a development
build" were the same question; they are not any more, and a diagnostics
panel should offer a log rather than an instrument.

- **Centre**: captured, never typed. A button that says "here" and
  stores the current fix. No geocoder, no address, no postcode parsing -
  and nothing for somebody to mistype. The coordinate is stored in
  app-private preferences with backup disabled, and never written to the
  trace, which gets pasted into chats.

  **Typed coordinates are not the escape hatch**, and the argument for
  them is a trap worth naming because it has already been made once. It
  goes: the objection to typing was that a pair of decimals cannot be
  checked by eye, the map button now checks them, therefore typing is
  fine. The flaw is that verifiable is not the same as usable - nobody
  knows their own house's latitude, so this is an affordance for
  developers wearing the clothes of a feature.

  If capture ever proves insufficient, the human answers are a map
  picker or an address, in that order, and both cost something real: a
  map SDK and tiles from Google, or a geocoder that sends the home
  address off the device in an app whose whole pitch is that nothing
  leaves it. Neither is needed yet, because enrolment REQUIRES being on
  the house network - so first setup happens at the house by
  construction, which is exactly where the button works.
- **Radius**: metres, floored at whatever the survey says is honest.
  Below that figure a fence is noise with a number on it.
- **Transition**: entered, left, or dwelling. Arrival is "entered after
  having been outside", which is why a bare "am I inside" is not enough.

## What a crossing does

The base offers two responses and the device picks, by overriding
`DeviceConfig.arrival`:

- **Announce** - the arriving device TAKES THE GRID. All nine slots
  become one glyph, with "Garage  -  Welcome home" under it, held for
  45 seconds and then gone. Every device currently picks this.

  The first version of this was a caption on the status line and it was
  wrong, instructively. It drew for four seconds, which is a
  notification rather than an offer - the owner missed it entirely
  while looking at the screen - and a caption under nine identical
  squares is not something anybody acts on from a driver's seat. An
  offer has to be a TARGET: large enough to hit without hunting for it,
  standing long enough to survive parking and looking up.

  On Android Automotive a system toast is the wrong instrument anyway -
  surfacing anything while driving is governed by distraction rules -
  and a control the app already owns, drawn large, is both allowed and
  the right size for the job.

  **More than one can arrive**, and it is the ordinary case rather than
  a corner: a garage door and a front door lock at one house cross two
  fences within metres of each other. The surface shows the SET - one
  offer fills the square, two sit side by side, four take a quarter
  each - so there is no rule about which device wins, and no queue of
  offers appearing one after another at somebody who is parking. Nine
  at once collapses to the size of the ordinary grid, which is the
  honest answer: if everything is on offer, nothing is special.
- **Event** - `Press.arrived()`, offered to whoever speaks for the
  control. Nothing overrides it yet, so an `Event` today is silence -
  it is the named, reachable hook for the device that wants one, with
  the arbitration already settled: a crossing landing during a press is
  dropped, because a routine mid-flight knows more about the door than
  a fence does.

An announcement changes nothing else - not the colour, not the motion,
not whether the control can be pressed. Something happened NEAR the
device; the device is exactly as it was.

Nothing in the base acts on a door, and the reason is sharper for an
event than for a press: a refresh follows somebody picking the app up,
but this follows a car MOVING. An implementation that pulsed would be a
garage door opened by driving past the house.

## Seeing it on an emulator

```
tools/emulator-approach.sh
```

That is the whole procedure. Run it, watch the screen. It drives the
emulator in from 300 m and the offer fires at the crossing; it reads
the fence's centre, radius and highlight off the device, so it follows
whatever is set in Settings rather than carrying a second copy of it.
Verified working 2026-12-15.

**Do not hand-roll this with `adb emu geo fix`.** It was tried and it
fails silently, four different ways, each of which looks like "the
geofence is broken":

- `Fence.inside` starts null, so the first fix of a session is never a
  crossing. One `geo fix` at the house does nothing, correctly.
- `Fence.sees` needs the whole accuracy circle on one side, and the
  emulator always reports `hAcc=5.0`. With a 75 m fence that makes
  70–80 m a dead band where a fix says nothing at all.
- `Homecoming` samples at `minTime` 3 s; closer fixes are dropped.
- **The LAN veto eats it.** A debug build bakes the real LAN address
  into `BuildConfig`, and an emulator on the house network reaches it,
  so every arrival is correctly suppressed as "the bridge was already
  answering". The script cuts the emulator's network for the approach
  and restores it after — which is what a phone on mobile data looks
  like thirty metres out.

To check the veto itself rather than the animation, pass
`--keep-network` and expect **no** offer.

**The offer stands for its full highlight, and nothing else ends it.**
Not a press, not a redraw. `Announce.arrived` grants the surface, sits
out the device's highlight, and releases it — the same shape as every
routine in `press/`. Press the offer and the door travels *full-size*;
the grid comes back when the clock runs out and at no other moment.

**Prominence is not a property of a look.** It lives on
`ObservedCanvas.offering`, where a `Press` cannot reach it, and that is
load-bearing rather than tidy. It used to be a field on `Appearance`
defaulting to `false`, so every routine building a fresh look — which
is every `DoorLook` method — revoked the surface without knowing the
field existed. Pressing the offer collapsed the glyph mid-routine, and
nothing had decided to do that. A doorbell holding the screen for the
length of a call needs the same guarantee and would have lost it on the
first status redraw.

It was not always so, and the bug is worth remembering because it was
invisible. The view kept `standing`, armed by `LaunchedEffect(offerKey)`
where `offerKey` was the device id plus the caption, while the canvas
never stopped offering. So an offer nobody acted on expired in the
*view* and stayed set in the *data* — and the next arrival built an
identical key, the effect never re-ran, and nothing drew. Ignore one
arrival and the following one was silent. One fact, two owners, exactly
as the rule warns. Pinned by
`HomewardTest."an arrival nobody acted on does not silence the next one"`.

**If the script shows no offer, suspect the veto before the app.** The
arrival is vetoed the moment the bridge answers, and the probe has a 2 s
connect timeout on a fix delivered at GPS's 3 s cadence — so restoring
the emulator's network too soon after the crossing lets that probe
succeed and the arrival is suppressed exactly as designed. The script
waits `AFTER_CROSSING_SECONDS` (10) before restoring for this reason.
Restoring at ~1 s and at ~4 s both lost that race and looked, every
time, like a broken geofence.

## What this is not

- **Not precise.** 5 m fences do not exist: open sky is 3-8 m and a
  driveway between two buildings is 10-30 m, biased. A radius smaller
  than the error is a coin toss with a radius.
- **Not a shape.** A polygon does not solve the approach problem - any
  shape containing the doorstep also contains the person walking up from
  the back garden. What separates arriving from pottering is history and
  motion: having been outside, and how fast.
- **Not a credential.** It gates nothing and refuses nothing. The
  enrolment phrase and the token remain the only things that decide who
  may open a door.

## Open, and the owner's to settle

1. **The override setting** (`canOverride`) was written for a fence that
   GATES a control - "out of range, so unavailable, unless overridden".
   Offer-on-arrival gates nothing, so the setting currently means
   nothing. Keep it for a gating feature later, or remove it?
2. ~~The phone~~ - **settled.** The phone gets the same foreground
   watcher the car does and nothing more: useful in a cradle, close to
   pointless in a pocket, and that is the honest end of it. Both ways of
   making it work while the app is shut are refused above - one on
   latency, one on not being automatic. If it is ever revisited the
   response is already chosen: a notification whose tap opens the app,
   never a door-opening button on the lock screen.
3. **Shipping the permission.** Nothing here reaches a release build
   until `ACCESS_FINE_LOCATION` is declared in one, which means
   rewriting docs/PRIVACY.md and answering Play's Data safety form.
   Worth doing once the walk-up has been driven a few times.
4. **The sample rate.** 3 s, chosen so that a car turning in at 50 km/h
   is seen within half a radius of the line. Unmeasured on a real drive,
   and the thing to watch is whether the announcement lands before the
   driveway rather than after it.
5. ~~The radius~~ - **settled at 75 m**, see above.
