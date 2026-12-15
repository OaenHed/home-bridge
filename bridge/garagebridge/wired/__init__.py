"""A garage door wired straight to this bridge, with no module in between.

THE WHOLE POINT OF THIS PACKAGE: the opener's wall button is a dry
contact across two screws, and the Pi can close a contact. Everything
the Meross path fought with came from a module that sits in front of
those screws and takes a STATE rather than a press - and a door already
in motion has no state left to give it, so a closing door could not be
stopped. Three payload shapes were tried against the real door and none
moved it; the vendor's own app cannot do it either.

So this package removes the module. A photorelay across the terminals of
a paired remote, and reed switches at both ends of the travel, read on
the Pi's own pins.

WHAT THAT BUYS, beyond the stop working:

    a real OPEN position      arrival is a switch closing, not a timer
                              expiring, so no grace period decides truth
    observed direction        from WHICH switch the door departed
    outside presses visible   the wall button, the remote and the
                              opener's own overtime close all move a
                              sensor, so the bridge sees them
    no pulse spacing          a dry contact lands or it does not, and
                              the owner has confirmed at the wall that
                              this opener stops and reverses at once

**It shares nothing with the Meross path on purpose.** Not the
controller, not the press ladder, not the device interface. The only
things in common are the family vocabulary every door speaks -
GarageDoor, DoorStatus, PressInterlock - and the simulated opener, which
describes how a garage door moves and would be wrong to have two of.
When the Meross path is deleted, nothing in here notices.

    DoorPins        two sensors and a contact. All the hardware there is
    SimulatedPins   the IDEAL hardware, in memory - a relay that always
                    fires and switches that tell the truth
    WiredDoor       the door itself, which stops inferring and reads
"""

from __future__ import annotations

from .door_pins import DoorPins
from .simulated_pins import SimulatedPins
from .wired_door import DEFAULT_CLOSE_GRACE_SECONDS, WiredDoor

__all__ = [
    "DEFAULT_CLOSE_GRACE_SECONDS",
    "DoorPins",
    "SimulatedPins",
    "WiredDoor",
]
