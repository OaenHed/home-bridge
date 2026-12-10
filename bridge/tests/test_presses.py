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

from garagebridge.controller import DoorController
from garagebridge.device import DoorDevice, SensorReading
from garagebridge.doorstate import Direction, DoorPosition, NextAction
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


async def sent_for(position, direction=Direction.NONE, sensor_closed=False):
    wire = Wire(fully_closed=sensor_closed)
    await press_for(position, direction, sensor_closed).send(wire)
    return wire.sent


# ------------------------------------------------------ one command only


async def test_a_shut_door_is_sent_open_and_nothing_else():
    """The only single-command state, and the only one allowed to be.

    Against a shut switch "open" is itself the command that fires, so a
    second command behind it would pulse the opener twice and stop the
    door it had just started.
    """
    assert await sent_for(SHUT, sensor_closed=True) == [OPEN]


# ------------------------------------------------------------- the pair


async def test_stopping_a_falling_door_sends_the_dead_value_first():
    """THE ONE THAT COST A DOOR, twice.

    Both values are already spent on a closing door: "closed" repeats
    what started it down, and "open" matches a switch reading
    not-closed. Each was tried alone against the real door and neither
    moved it, while the bridge reported a stop and the door ran to the
    floor.

    So the dead one goes first. It cannot move the door - that is why it
    was chosen - but the module takes it as the last thing it was told,
    and the "closed" behind it is then new on both counts.
    """
    assert await sent_for(DoorPosition.CLOSING, Direction.DOWN) == [OPEN, SHUT]


async def test_reversing_a_stopped_door_sends_the_pair():
    """Caught the same way: the stop that put it here was "closed" and
    the switch reads not-closed. It used to start working on its own
    after about half a minute, which is how long the module takes to
    forget."""
    assert await sent_for(DoorPosition.STOPPED, Direction.UP) == [OPEN, SHUT]
    assert await sent_for(DoorPosition.STOPPED, Direction.DOWN) == [OPEN, SHUT]


async def test_the_presses_that_always_worked_send_the_pair_too():
    """Closing an open door and stopping a rising one never needed the
    first command - in both, "closed" already differs from the switch
    AND from the last thing sent. They send it anyway: it does nothing
    to a not-shut door, and one form for every not-shut state is one
    fewer place to be wrong."""
    assert await sent_for(DoorPosition.OPEN) == [OPEN, SHUT]
    assert await sent_for(DoorPosition.OPENING, Direction.UP) == [OPEN, SHUT]


async def test_a_door_nobody_can_place_lets_the_switch_decide():
    """Position unknown, which is the state after a restart. The switch
    is the one fact available and it is enough to pick the form."""
    assert await sent_for(DoorPosition.UNKNOWN, sensor_closed=True) == [OPEN]
    assert await sent_for(DoorPosition.UNKNOWN, sensor_closed=False) == [OPEN, SHUT]


# ------------------------------------------------- what each one claims


def test_each_state_answers_for_itself():
    for position, direction, action, becomes in (
        (SHUT, Direction.NONE, NextAction.OPEN, DoorPosition.OPENING),
        (DoorPosition.OPEN, Direction.NONE, NextAction.CLOSE, DoorPosition.CLOSING),
        (DoorPosition.OPENING, Direction.UP, NextAction.STOP, DoorPosition.STOPPED),
        (DoorPosition.CLOSING, Direction.DOWN, NextAction.STOP, DoorPosition.STOPPED),
        (DoorPosition.STOPPED, Direction.UP, NextAction.CLOSE, DoorPosition.CLOSING),
        (DoorPosition.STOPPED, Direction.DOWN, NextAction.OPEN, DoorPosition.OPENING),
        (DoorPosition.NOT_CLOSED, Direction.NONE, NextAction.UNKNOWN,
         DoorPosition.MOVING),
    ):
        press = press_for(position, direction, position is SHUT)
        assert press.action is action, press
        assert press.becomes is becomes, press


def test_a_stop_keeps_the_direction_it_was_travelling():
    """Deliberate: the press after a stop alternates off it."""
    assert press_for(DoorPosition.OPENING, Direction.UP, False).heading is None
    assert press_for(DoorPosition.CLOSING, Direction.DOWN, False).heading is None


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

    await door.press()                       # STOP

    assert not module.is_moving, "the door must actually stop"
    assert 0.0 < module.travel_fraction < 1.0, "and stop part way, not at the floor"
    assert (await door.refresh()).position is DoorPosition.STOPPED
