"""One press of a door, written out once per state the door can be in.

There is no rule here, and that is deliberate. Four attempts were made
to express "what does a press do" as a single rule over the sensor, the
last command and a clock, and every one of them was right about most of
the door and wrong about a corner of it - the corner being, twice, the
only press that matters: stopping a door on its way down. A rule that is
wrong somewhere looks right everywhere.

So each state the door can be in gets its own class. It says what the
opener will do, what to believe afterwards, and what to put on the wire
to make it happen - and nothing it says is derived from what another
state says. A wrong answer here can only be wrong about one state, and
it can be fixed without touching any of the others.

WHY SOME OF THEM SEND TWICE
---------------------------

The MSG100 has no "press the button". It is given a state, and it throws
its relay only when that state is new to it. Two things make a state
old, and both were established at a real door:

    the reed switch   it ignores "be open" while the switch reads
                      not-closed, and "be closed" while it reads closed
    the last command  it ignores a repeat of what it was last told,
                      until it forgets - somewhere under half a minute

A door on its way down is caught by both at once. The switch reads
not-closed, so "open" is ignored; the command that started it down was
"closed", so "closed" is ignored too. Both values are dead and the door
cannot be stopped - which is what happened, twice, with the screen
reporting a stop while the door ran to the floor.

The way out is to spend the dead value first. "Open" does nothing to a
door the switch calls not-closed - that half of the behaviour has held
since the first day of this project - but the module still takes it as
the last thing it was told. The "closed" that follows is then new on
both counts, and the relay fires.

So the pair is a command chosen because it CANNOT move the door,
followed by the one that does. Anything standing not-closed uses it. A
shut door does not, and must not: against a shut switch the first
command is the one that fires.
"""

from __future__ import annotations

import abc

from .device import DoorDevice
from .doorstate import Direction, DoorPosition, NextAction


class DoorPress(abc.ABC):
    """What one press does to a door in one particular state."""

    #: What the opener will do with it, for the caller's button.
    action: NextAction
    #: What the door becomes once the relay fires.
    becomes: DoorPosition
    #: Which way it is then travelling, or None to keep what it had.
    heading: Direction | None

    @abc.abstractmethod
    async def send(self, device: DoorDevice) -> None:
        """Put whatever it takes on the wire. One command, or two."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.action.value} -> {self.becomes.value})"


class _Wakes(DoorPress):
    """The two-command form, for any door standing not-closed.

    The first command is chosen BECAUSE the module will ignore it: "be
    open", said to a door whose switch already reads not-closed. Nothing
    moves. What it does do is become the last thing the module was told,
    which is what frees the command behind it.
    """

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.OPEN)
        await device.request(DoorPosition.CLOSED)


class OpensAShutDoor(DoorPress):
    """The one state that sends a single command, and the only one that
    may: against a shut switch, "be open" is itself the command that
    fires. Sending anything after it would pulse the opener twice and
    stop the door it had just started."""

    action = NextAction.OPEN
    becomes = DoorPosition.OPENING
    heading = Direction.UP

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.OPEN)


class ClosesAnOpenDoor(_Wakes):
    action = NextAction.CLOSE
    becomes = DoorPosition.CLOSING
    heading = Direction.DOWN


class StopsARisingDoor(_Wakes):
    """Stops dead, part way, and KEEPS its direction - the press after
    this one alternates off whichever way it had been travelling."""

    action = NextAction.STOP
    becomes = DoorPosition.STOPPED
    heading = None


class StopsAFallingDoor(_Wakes):
    """THE ONE THIS FILE EXISTS FOR.

    No single command stops a falling door. "Closed" repeats what
    started it down; "open" matches the switch. Both are ignored, the
    door keeps going, and the bridge records a stop that never happened.
    """

    action = NextAction.STOP
    becomes = DoorPosition.STOPPED
    heading = None


class ReversesAStoppedDoor(_Wakes):
    """A door stopped part way, sent the other way.

    Caught by the same two-sided silence as the falling door: the stop
    that put it here was "closed", and the switch reads not-closed. It
    used to come back to life on its own after about half a minute,
    which is how long the module takes to forget. It no longer waits.

    Its three facts are constructor arguments because the opener's
    answer depends on which way the door had been going, and that is
    the whole of the difference - not enough to be worth two classes.
    """

    def __init__(self, action: NextAction, becomes: DoorPosition, heading: Direction):
        self.action = action
        self.becomes = becomes
        self.heading = heading


class MovesADoorThatIsNotShut(_Wakes):
    """Somewhere not-closed, with no idea which way it last went.

    After a close that did not complete, or a restart. The pulse starts
    the motor; which way it goes is the opener's business and is not
    promised here.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.MOVING
    heading = Direction.NONE


class PressesADoorNobodyCanPlace(DoorPress):
    """Position unknown, so the SWITCH alone decides what to send.

    It is the one fact available and it is enough to choose safely
    between the two forms: a shut switch takes the single command,
    anything else takes the pair. Nothing is claimed about the result -
    the sensor read afterwards will say more than a guess here could.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.UNKNOWN
    heading = Direction.NONE

    def __init__(self, sensor_closed: bool):
        self._sensor_closed = sensor_closed

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.OPEN)
        if not self._sensor_closed:
            await device.request(DoorPosition.CLOSED)


def press_for(
    position: DoorPosition, direction: Direction, sensor_closed: bool
) -> DoorPress:
    """Which one applies. A lookup by state, not a derivation.

    CLOSED is asked first because it is the one position the sensor
    actually observes, and the one that must take the single-command
    form.
    """
    if position is DoorPosition.CLOSED:
        return OpensAShutDoor()

    if position is DoorPosition.OPENING:
        return StopsARisingDoor()

    if position is DoorPosition.CLOSING:
        return StopsAFallingDoor()

    if position is DoorPosition.MOVING:
        # Moving, but we never promised which way. A press stops it, and
        # afterwards we still cannot say which way it had been going.
        return ReversesAStoppedDoor(
            NextAction.STOP, DoorPosition.STOPPED, Direction.NONE
        )

    if position is DoorPosition.OPEN:
        return ClosesAnOpenDoor()

    if position in (DoorPosition.STOPPED, DoorPosition.NOT_CLOSED):
        if direction is Direction.UP:
            return ReversesAStoppedDoor(
                NextAction.CLOSE, DoorPosition.CLOSING, Direction.DOWN
            )
        if direction is Direction.DOWN:
            return ReversesAStoppedDoor(
                NextAction.OPEN, DoorPosition.OPENING, Direction.UP
            )
        return MovesADoorThatIsNotShut()

    return PressesADoorNobodyCanPlace(sensor_closed)
