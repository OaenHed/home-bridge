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

import abc

from .device import DoorDevice
from .doorstate import Direction, DoorPosition, NextAction


class DoorPress(abc.ABC):
    """What one press does to a door in one particular state."""

    #: What the opener will do with it, for the caller's button.
    action: NextAction
    #: What the door becomes once the press lands.
    becomes: DoorPosition
    #: Which way it is then travelling, or None to keep what it had.
    heading: Direction | None

    @property
    def acts(self) -> bool:
        """Whether pressing does anything at all.

        True for all but one of these. The exception is a door already
        travelling behind a device that cannot pulse - see
        WaitsForTheDoorToArrive - and it is the only honest answer
        there, because the alternative is a command the hardware drops
        in silence.
        """
        return True

    @abc.abstractmethod
    async def send(self, device: DoorDevice) -> None:
        """Put whatever it takes on the wire."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.action.value} -> {self.becomes.value})"


class OpensAShutDoor(DoorPress):
    action = NextAction.OPEN
    becomes = DoorPosition.OPENING
    heading = Direction.UP

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.OPEN)


class ClosesAnOpenDoor(DoorPress):
    action = NextAction.CLOSE
    becomes = DoorPosition.CLOSING
    heading = Direction.DOWN

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)


class StartsAStoppedDoor(DoorPress):
    """A door standing part way, sent whichever way it was not going.

    Which way that is depends on how it got there, so the three facts
    are constructor arguments - the opener's own alternating behaviour,
    and the whole of the difference between the two cases.
    """

    def __init__(self, action: NextAction, becomes: DoorPosition, heading: Direction):
        self.action = action
        self.becomes = becomes
        self.heading = heading

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)


class MovesADoorThatIsNotShut(DoorPress):
    """Somewhere not-closed, with no idea which way it last went.

    After a close that did not complete, or a restart. The press starts
    the motor; which way it goes is the opener's business and is not
    promised here.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.MOVING
    heading = Direction.NONE

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)


class StopsAMovingDoor(DoorPress):
    """For hardware that can actually pulse. Not the MSG100.

    A dry contact across the opener's button terminals, or a myQ, stops
    a door going either way - which is simply what the wall button does.
    The direction is KEPT deliberately: the press after a stop
    alternates off whichever way it had been travelling.
    """

    action = NextAction.STOP
    becomes = DoorPosition.STOPPED
    heading = None

    def __init__(self, sensor_closed: bool):
        self._sensor_closed = sensor_closed

    async def send(self, device: DoorDevice) -> None:
        await device.request(
            DoorPosition.OPEN if self._sensor_closed else DoorPosition.CLOSED
        )


class WaitsForTheDoorToArrive(DoorPress):
    """A door already travelling, behind a device that cannot pulse.

    THE ONE PRESS THAT SENDS NOTHING, and the reason this is a class
    rather than a branch. There is no command that reaches a moving door
    through an MSG100 - see the module docstring - so the control is
    offered nothing until the door gets where it is going.

    What it replaces is worse than a dead button. The bridge used to
    send a command the module dropped in silence and then write
    "Stopped partway" over a door running to the floor. Twice.

    The door's own position and heading are kept, because that is what
    it is still doing.
    """

    action = NextAction.UNKNOWN

    @property
    def acts(self) -> bool:
        return False

    def __init__(self, becomes: DoorPosition, heading: Direction):
        self.becomes = becomes
        self.heading = heading

    async def send(self, device: DoorDevice) -> None:
        """Nothing. Deliberately, and the only `send` that is empty."""


class PressesADoorNobodyCanPlace(DoorPress):
    """Position unknown, so the SWITCH alone decides what to send.

    It is the one fact available after a restart, and it is enough:
    whichever value contradicts the switch is the one that fires.
    Nothing is claimed about the result - the sensor read afterwards
    will say more than a guess here could.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.UNKNOWN
    heading = Direction.NONE

    def __init__(self, sensor_closed: bool):
        self._sensor_closed = sensor_closed

    async def send(self, device: DoorDevice) -> None:
        await device.request(
            DoorPosition.OPEN if self._sensor_closed else DoorPosition.CLOSED
        )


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
