# Privacy policy — Home bridge (Android app)

_Last updated: 6 December 2026_

This app controls a garage door opener through a bridge that **you** run on
your own network. It is not a service. There is no account to create, no
server operated by the developer, and nothing to sign in to.

## What is collected

**Nothing.** The developer receives no data from this app of any kind: no
analytics, no crash reporting, no advertising identifiers, no usage
statistics. There is no third-party SDK in the app that reports anywhere.

## What is stored, and where

All of it stays in the app's private storage on your device:

- The address of your bridge, as you entered it or chose it from a search.
- A token your own bridge issued to this device when you enrolled it. It is
  write-only from the app's point of view: it is sent to your bridge to
  prove which device is asking, and nowhere else.
- What you have called each device, which ones are switched on, which slot
  each occupies and which icon it wears.
- The centre and radius of any geofence you have set. The centre is a
  coordinate you captured by standing somewhere and pressing a button;
  it is never written to the diagnostic log. See below.
- A local diagnostic log of what the app did — presses, replies, failures.
  It is readable in Settings and is never transmitted.

Android backup is switched **off** for this app (`allowBackup="false"`), so
none of the above is copied to Google Drive or to a new phone. Uninstalling
removes all of it.

## What leaves your device

Two things, both on your own network or to your own bridge:

- **Requests to your bridge.** Reading a door's state and pressing it,
  carrying the token above. The address is the one you configured; nothing
  else is contacted.
- **A discovery query.** When you press the search button in Settings, the
  app asks the local network whether a bridge is announcing itself, using
  mDNS. It is a question asked on your LAN; no reply goes anywhere else.

## Location

The app asks for **precise location** (`ACCESS_FINE_LOCATION`), and uses
it to answer one question: have you just arrived home?

- **While the app is open and in front of you, and at no other time.**
  There is no background location permission, no service running behind
  the app, and nothing sampling while the screen is off or the app is
  shut.
- You set the centre of a fence by standing there and pressing a button.
  That coordinate is stored in the app's private storage, with backup
  off.
- Your position is compared with that coordinate **on your device** and
  then discarded. No location data is transmitted anywhere - not to the
  developer, not to your bridge, not to anybody. None of it is written
  to the diagnostic log.
- Arriving puts one line on the app's own status line - "Garage -
  Welcome home". It does not open anything, and nothing in the app acts
  on a door because of where you are.
- **One thing you can send, by pressing it:** beside a stored centre
  there is a map button. Pressing it hands that coordinate to whichever
  map app you have installed, which will send it to its own servers in
  order to draw you a map, under that app's own privacy policy. Nothing
  happens unless you press it.
- Granting it is optional. Decline, and every other part of the app
  works exactly as before.

## Permissions

- `INTERNET` — to reach your bridge.
- `ACCESS_NETWORK_STATE` — to tell whether there is a network at all before
  trying.
- `ACCESS_FINE_LOCATION` — to notice that you have arrived home, while the
  app is open. See above. Optional.

## Children

The app is not directed at children and collects nothing from anyone.

## Changes

If this policy changes, the date at the top changes with it, and the
history is visible in the repository that hosts this file.

## Contact

bradleyallan@gmail.com
