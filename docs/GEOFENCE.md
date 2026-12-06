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

| | Trigger | Permission | Play |
|---|---|---|---|
| Car, app open | sampled while in use | `ACCESS_FINE_LOCATION` | nothing |
| Phone, app shut | `GeofencingClient` | `ACCESS_BACKGROUND_LOCATION` | disclosure, form, review |

**Build the first.** On a car, "the app is on the centre screen during
the drive home" is an ordinary state; on a phone it is a fiction. That
asymmetry is the whole reason the cheap version is worth having: it
covers the case that matters without the compliance cost.

The second is a decision to take later, deliberately, once there is
evidence the first is useful.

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

- **Centre**: captured, never typed. A button that says "here" and
  stores the current fix. No geocoder, no address, no postcode parsing -
  and nothing for somebody to mistype. The coordinate is stored in
  app-private preferences with backup disabled, and never written to the
  trace, which gets pasted into chats.
- **Radius**: metres, floored at whatever the survey says is honest.
  Below that figure a fence is noise with a number on it.
- **Transition**: entered, left, or dwelling. Arrival is "entered after
  having been outside", which is why a bare "am I inside" is not enough.

## What a crossing does

The base offers two responses and the device picks:

- **Announce** - the status line the tile already owns. On Android
  Automotive a system toast is the wrong instrument: surfacing anything
  while driving is governed by distraction rules, and the tile's own
  line is both allowed and already there.
- **Event** - handed to the device, which decides. A garage door arms
  itself and offers the press. A lock might do nothing at all.

Nothing in the base acts on a door. That is the point of the split.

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
2. **The phone.** With the app shut it cannot offer anything. Is a
   foreground-only fence worth having on the phone at all, or is this a
   car feature that the phone simply does not get?
3. ~~The radius~~ - **settled at 75 m**, see above.
