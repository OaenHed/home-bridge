# Geofencing: what it is for, and what it refuses to be

_Decided 2026-12-06. The numbers in here are placeholders until the
survey has been walked - see `diag/Survey.kt`._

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
3. **The radius**, once the walk has been done.
