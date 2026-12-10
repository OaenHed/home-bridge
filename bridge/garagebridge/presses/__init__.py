"""One press of a door, written out once per state the door can be in.

There is no rule here, and that is deliberate. Four attempts were made
to express "what does a press do" as a single rule over the sensor, the
last command and a clock. Each was right about most of the door and
wrong about a corner, and twice the corner was the only press that
matters. A rule that is wrong somewhere looks right everywhere.

So each state gets its own class. It says what the opener will do, what
to believe afterwards, and what to put on the wire - and nothing it says
is derived from what another state says. A wrong answer can only be
wrong about one state, and it can be fixed without touching the others.

WHAT A STOP NEEDS, AND WHAT THE MSG100 HASN'T GOT
-------------------------------------------------

Stopping a door part way needs a PULSE: a contact closed for a moment,
exactly like the button on the garage wall. Given one, the opener stops
a door going either way, every time.

The MSG100 cannot produce one on demand. It takes a STATE - "the door
should be open", "the door should be closed" - and throws its relay only
when that state is new to it. Two things make a state old, and a door in
motion is caught by both at once:

    the reed switch   "be open" does nothing while the switch reads
                      not-closed
    the last command  "be closed" does nothing when "closed" is what
                      started the door down in the first place

Three attempts were made against the real door and none of them moved
it: `open:0` alone, `open:1` alone, and `open:1` followed by `open:0`
125ms apart. The last one failed because the module discards a command
that matches the switch WITHOUT recording it, so the second was still a
repeat. The Meross app cannot stop the door either, which settles it as
firmware rather than protocol.

So a stop belongs to the device, not to the door. A device that pulses
offers one; a device that commands positions does not, and says so
rather than sending something that will be silently dropped while the
screen reports a stop that never happened. See DoorDevice.pulses.
"""

from __future__ import annotations

from .closes_an_open_door import ClosesAnOpenDoor
from .door_press import DoorPress
from .moves_a_door_that_is_not_shut import MovesADoorThatIsNotShut
from .opens_a_shut_door import OpensAShutDoor
from .presses_a_door_nobody_can_place import PressesADoorNobodyCanPlace
from .starts_a_stopped_door import StartsAStoppedDoor
from .stops_a_moving_door import StopsAMovingDoor
from .waits_for_the_door_to_arrive import WaitsForTheDoorToArrive
from ..doorstate import Direction, DoorPosition, NextAction

__all__ = [
    "DoorPress",
    "press_for",
    "ClosesAnOpenDoor",
    "MovesADoorThatIsNotShut",
    "OpensAShutDoor",
    "PressesADoorNobodyCanPlace",
    "StartsAStoppedDoor",
    "StopsAMovingDoor",
    "WaitsForTheDoorToArrive",
]


def press_for(
    position: DoorPosition,
    direction: Direction,
    sensor_closed: bool,
    pulses: bool = True,
) -> DoorPress:
    """Which one applies. A lookup by state, not a derivation.

    `pulses` is the device's answer to "does a request reach the opener
    as a button press". It decides exactly one thing - whether a door
    already in motion can be interrupted - and nothing else. See
    DoorDevice.pulses.
    """
    if position.is_moving:
        if pulses:
            return StopsAMovingDoor(sensor_closed)
        return WaitsForTheDoorToArrive(position, direction)

    if position is DoorPosition.CLOSED:
        return OpensAShutDoor()

    if position is DoorPosition.OPEN:
        return ClosesAnOpenDoor()

    if position in (DoorPosition.STOPPED, DoorPosition.NOT_CLOSED):
        if direction is Direction.UP:
            return StartsAStoppedDoor(
                NextAction.CLOSE, DoorPosition.CLOSING, Direction.DOWN
            )
        if direction is Direction.DOWN:
            return StartsAStoppedDoor(
                NextAction.OPEN, DoorPosition.OPENING, Direction.UP
            )
        return MovesADoorThatIsNotShut()

    return PressesADoorNobodyCanPlace(sensor_closed)
