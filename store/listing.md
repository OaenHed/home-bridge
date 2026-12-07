# Main store listing

Paste-ready copy. Lengths are Play's limits, and both strings are
written to be true of the app as it exists rather than of the app it
might become - a listing that oversells is the one thing here that
could earn a one-star review from somebody who read it correctly.

## App name (30 characters)

    Home bridge

## Short description (80 characters)

    Open your garage door from the car, through a bridge you run yourself.

## Full description (4000 characters)

    A button for your garage door, on your phone and on your car's
    screen.

    THIS APP NEEDS A BRIDGE YOU RUN YOURSELF. It talks to a small
    service on a Raspberry Pi on your own network, which is what
    actually speaks to the opener. Without one there is nothing for it
    to control, and nothing it can do for you.

    What it does:

    - One press, the same as the button screwed to the garage wall. No
      separate open and close: the opener decides what a press means,
      and the app does not pretend otherwise.
    - Shows what the door is doing - shut, opening, stopped partway -
      read from the opener rather than remembered from the last press.
    - Holds back a press that would surprise somebody. If the door is
      already open and you press "open" out of habit, it says so
      instead of closing it on whoever is underneath.
    - A home-screen widget, and a tile on an Android Automotive head
      unit.
    - Several doors, each with its own name, icon and slot.
    - Notices that you have arrived home, while the app is open, and
      says so on its own status line. It offers the press; it never
      opens a door by itself.

    What it does not do:

    - No account, no cloud service, no advertising, no analytics. The
      developer receives nothing: the only thing this app ever contacts
      is your own bridge, at an address you enter.
    - No tracking. Location is optional, is used only while the app is
      open and in front of you, and never leaves your phone: your
      position is compared with a point you chose and then discarded.
      Nothing is sent anywhere and nothing is written to the app's log.
    - Nothing opens a door because of where you are. Arriving puts a
      line on the screen and waits for you.

    Setting up takes two things: the address of your bridge, which the
    app can find on your network by itself, and a one-time enrolment
    phrase you set on the bridge. Each device gets its own credential,
    and any of them can be revoked on its own.

    The bridge is open source. Everything the app stores stays on the
    device, and uninstalling removes it.

## Categorisation

- **App category:** House & Home
- **Tags:** home automation, remote control
- **Contact email:** bradleyallan@gmail.com
- **Privacy policy:** the URL of `docs/PRIVACY.md`

## Release notes (500 characters)

In `store/release-notes-v4.txt`, paste-ready and with no leading
whitespace - text indented inside a markdown block arrives in the
Console's box still indented. 456 characters.

The limit bites: an earlier set ran to 570 and the Console refuses to
move on, without saying which field is wrong.

## Graphics

- **App icon:** `store/icon-512.png`
- **Feature graphic:** `store/feature-1024x500.png`
- **Phone screenshots:** `store/home.png`, `store/settings.png`

Play wants at least two phone screenshots and will not publish without
them. See the warning in car/PUBLISHING.md about what the settings
screen has on it.
