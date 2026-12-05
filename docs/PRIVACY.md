# Privacy policy — Home bridge (Android app)

_Last updated: 2 December 2026_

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
- The text of any geofence you have typed in. See below.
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

The app requests **no location permission** and does not sample your
position. The geofence fields in Settings are text you type; nothing in
this version reads them or acts on them.

## Permissions

- `INTERNET` — to reach your bridge.
- `ACCESS_NETWORK_STATE` — to tell whether there is a network at all before
  trying.

## Children

The app is not directed at children and collects nothing from anyone.

## Changes

If this policy changes, the date at the top changes with it, and the
history is visible in the repository that hosts this file.

## Contact

bradleyallan@gmail.com
