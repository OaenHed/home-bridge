"""One press per door state, and what each one puts on the wire.

The point of the design is that these cannot drift into each other. A
single rule over the sensor, the last command and a clock was tried four
times; each was right about most of the door and wrong about a corner,
and twice the corner was the only press that matters.

So there is a test per state, and the states that need two commands say
so in their own assertion rather than inheriting it from a rule.
"""

from __future__ import annotations

import pytest

from conftest import FakeClock

from garagebridge.device import DoorDevice, SensorReading
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import Direction, DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.presses import press_for
from garagebridge.simulated import SimulatedDoorDevice

pytestmark = pytest.mark.anyio

OPEN = DoorPosition.OPEN
SHUT = DoorPosition.CLOSED


class Wire(DoorDevice):
    """Writes down what was sent, in order, and nothing else."""

    def __init__(self, fully_closed: bool = False) -> None:
        self.fully_closed = fully_closed
        self.sent: list[DoorPosition] = []

    async def read(self) -> SensorReading:
        return SensorReading(fully_closed=self.fully_closed)

    async def request(self, target: DoorPosition) -> None:
        self.sent.append(target)


async def sent_for(
    position, direction=Direction.NONE, sensor_closed=False, pulses=False
):
    """pulses defaults to False - the hardware this is wired to."""
    wire = Wire(fully_closed=sensor_closed)
    await press_for(position, direction, sensor_closed, pulses).send(wire)
    return wire.sent


# ------------------------------------------------------ one command only


async def test_a_shut_door_is_sent_open_and_nothing_else():
    """The only single-command state, and the only one allowed to be.

    Against a shut switch "open" is itself the command that fires, so a
    second command behind it would pulse the opener twice and stop the
    door it had just started.
    """
    assert await sent_for(SHUT, sensor_closed=True) == [OPEN]


# ------------------------------------------------- one command, always


async def test_every_door_at_rest_is_sent_the_value_the_switch_contradicts():
    """The whole of what an MSG100 can be asked to do.

    A shut switch takes "open"; anything else takes "closed". That is
    the one command that is new to the module, so it is the one that
    throws the relay, and which way the door then travels is the
    opener's decision from its single button.
    """
    assert await sent_for(SHUT, sensor_closed=True) == [OPEN]
    assert await sent_for(DoorPosition.OPEN) == [SHUT]
    assert await sent_for(DoorPosition.STOPPED, Direction.UP) == [SHUT]
    assert await sent_for(DoorPosition.STOPPED, Direction.DOWN) == [SHUT]
    assert await sent_for(DoorPosition.NOT_CLOSED) == [SHUT]


async def test_a_door_nobody_can_place_lets_the_switch_decide():
    """Position unknown, which is the state after a restart."""
    assert await sent_for(DoorPosition.UNKNOWN, sensor_closed=True) == [OPEN]
    assert await sent_for(DoorPosition.UNKNOWN, sensor_closed=False) == [SHUT]


# --------------------------------------------- the door already moving


async def test_a_travelling_door_is_sent_NOTHING():
    """THE ONE THIS FILE EXISTS FOR, and it is a refusal.

    A door in motion has no command left. "Closed" repeats what started
    it down and "open" matches a switch reading not-closed, so both are
    dropped in silence. Three shapes were tried against the real door -
    `open:0`, `open:1`, and the two of them 125ms apart - and none moved
    it. The Meross app cannot stop it either, which puts it in the
    firmware.

    So nothing goes out. What that replaces is worse than a dead button:
    the bridge sent a command the module ignored and then wrote
    "Stopped partway" over a door running to the floor.
    """
    assert await sent_for(DoorPosition.CLOSING, Direction.DOWN, pulses=False) == []
    assert await sent_for(DoorPosition.OPENING, Direction.UP, pulses=False) == []


async def test_hardware_that_can_pulse_still_stops_it():
    """The limitation is the module's, not the door's. A dry contact
    across the opener's button terminals - or a myQ - stops a door
    going either way, because that is all the wall button is."""
    assert await sent_for(DoorPosition.CLOSING, Direction.DOWN, pulses=True) == [SHUT]
    assert await sent_for(DoorPosition.OPENING, Direction.UP, pulses=True) == [SHUT]

    stops = press_for(DoorPosition.CLOSING, Direction.DOWN, False, pulses=True)
    assert stops.action is NextAction.STOP
    assert stops.becomes is DoorPosition.STOPPED
    assert stops.acts


# ------------------------------------------------- what each one claims


def test_each_state_answers_for_itself():
    for position, direction, action, becomes in (
        (SHUT, Direction.NONE, NextAction.OPEN, DoorPosition.OPENING),
        (DoorPosition.OPEN, Direction.NONE, NextAction.CLOSE, DoorPosition.CLOSING),
        (DoorPosition.OPENING, Direction.UP, NextAction.UNKNOWN,
         DoorPosition.OPENING),
        (DoorPosition.CLOSING, Direction.DOWN, NextAction.UNKNOWN,
         DoorPosition.CLOSING),
        (DoorPosition.STOPPED, Direction.UP, NextAction.CLOSE, DoorPosition.CLOSING),
        (DoorPosition.STOPPED, Direction.DOWN, NextAction.OPEN, DoorPosition.OPENING),
        (DoorPosition.NOT_CLOSED, Direction.NONE, NextAction.UNKNOWN,
         DoorPosition.MOVING),
    ):
        press = press_for(position, direction, position is SHUT, False)
        assert press.action is action, press
        assert press.becomes is becomes, press


def test_a_stop_keeps_the_direction_it_was_travelling():
    """Where a stop exists at all. Deliberate: the press after a stop
    alternates off whichever way the door had been going."""
    stop = press_for(DoorPosition.OPENING, Direction.UP, False, pulses=True)
    assert stop.heading is None


def test_a_door_that_cannot_be_interrupted_keeps_doing_what_it_was_doing():
    waiting = press_for(DoorPosition.CLOSING, Direction.DOWN, False, pulses=False)

    assert not waiting.acts
    assert waiting.becomes is DoorPosition.CLOSING
    assert waiting.heading is Direction.DOWN


# ------------------------------------------------ against a whole module


async def test_the_sequence_that_broke():
    """Open, let it run, stop it on the way down. End to end.

    The real door did this twice and did not stop either time - once
    with "closed", once with "open" - because a closing door has no
    single command left. This runs it against a module that models both
    halves of that silence, so it fails here before it fails in a
    garage.
    """
    clock = FakeClock()
    module = SimulatedDoorDevice(clock=clock, travel_seconds=12.0)
    door = DoorController(
        device=module, clock=clock, open_seconds=12.0, close_seconds=12.0
    )
    await door.refresh()

    await door.press()                       # open from shut
    clock.advance(13)
    await door.refresh()
    assert not module.is_moving, "fully open"

    await door.press()                       # close it
    clock.advance(4)
    assert module.is_moving, "on its way down"

    outcome = await door.press()             # try to stop it

    assert outcome.result is PressResult.UNREACHABLE_WHILE_MOVING
    assert module.is_moving, "nothing was sent, so nothing changed"
    assert outcome.status.position is DoorPosition.CLOSING, (
        "and the door is still described as what it is still doing - this "
        "used to read STOPPED while it ran to the floor"
    )
    assert not outcome.status.can_press
