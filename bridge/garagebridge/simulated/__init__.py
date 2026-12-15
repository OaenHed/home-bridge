"""A fake MSG100 bolted to a fake Chamberlain, so the whole stack runs
before the hardware arrives.

Two classes, and the difference matters:

    SimulatedDoorDevice   the fake HARDWARE. A DoorDevice, so it goes
                          where an MSG100 goes.
    SimulatedDoor         a whole door, ready to be catalogued. A
                          GarageDoor in its own right, which is what
                          lets a bridge offer one BESIDE a real door
                          rather than putting the real door into a mode.

Two behaviours have to be modelled or the tests are worthless:

*The opener.* One pulse alternates what it does. From rest it moves the
opposite way to last time; while moving it stops dead partway. That is why
a single button can leave a door half open.

*The MSG100 firmware.* Its API takes an intent - open or close - not a
pulse, and it fires the relay only when that intent disagrees with its reed
switch. Ask it to open a door the switch says is already not-closed and
nothing happens at all. That quirk is the reason DoorController has to
choose its intent based on the sensor rather than on what it wants.
"""

from __future__ import annotations

from ..fields import BOOLEAN, Field, FieldSet
from ..garagedoor import DOOR_FIELDS, GarageDoor


from .simulated_door import SimulatedDoor
from .simulated_opener import CLOSED_ENOUGH
from .simulated_opener import OBSTRUCTION_AT
from .simulated_opener import OPENER_DEBOUNCE_SECONDS
from .simulated_door_device import SimulatedDoorDevice
from .simulated_opener import SimulatedOpener
from .simulated_door_driver import SIMULATED_DOOR_FIELDS, SimulatedDoorDriver


__all__ = [
    "SimulatedOpener",
    "SIMULATED_DOOR_FIELDS",
    "CLOSED_ENOUGH",
    "OPENER_DEBOUNCE_SECONDS",
    "OBSTRUCTION_AT",
    "SimulatedDoor",
    "SimulatedDoorDevice",
    "SimulatedDoorDriver",
]


