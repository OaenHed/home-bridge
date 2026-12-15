"""The door an owner can add behaves like the hardware being built.

A simulated door is not a fake MSG100. It is a fake of the thing this
project is moving to: a photorelay across the opener's own button
terminals, which stops a travelling door and reverses it at once. That
is the whole reason for leaving the Meross, so the path a client
actually drives has to show it.

NOTHING HERE IS NEW LOGIC. The stop, the STOPPED position, the
direction surviving it and the reversal off it were built, tested and
working long before the Meross investigation. They were never deleted
when that module turned out not to support them - they were gated
behind SimulatedDoorDevice.pulses. These tests exist so that gate
cannot be closed again by accident on the path people use.
"""

from __future__ import annotations

import pytest

from conftest import FakeClock

from garagebridge.doorstate import Direction, DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.simulated import SimulatedDoor

pytestmark = pytest.mark.anyio

TRAVEL = 12.0
SPACING = 1.5


def a_door(starts_open: bool = False) -> tuple[SimulatedDoor, FakeClock]:
    clock = FakeClock()
    door = SimulatedDoor(
        clock=clock,
        identifier="test",
        open_seconds=TRAVEL,
        close_seconds=TRAVEL,
        starts_open=starts_open,
    )
    return door, clock


async def test_a_rising_door_can_be_stopped_part_way():
    door, clock = a_door()
    await door.refresh()
    await door.press()
    clock.advance(4)
    assert (await door.refresh()).position is DoorPosition.OPENING

    outcome = await door.press()

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.STOPPED
    assert outcome.status.direction is Direction.UP, (
        "it keeps the direction it was travelling, because the press "
        "after a stop alternates off it"
    )


async def test_a_FALLING_door_can_be_stopped_part_way():
    """The press the Meross could not deliver, and the reason for the move.

    Three payload shapes were tried against the real door and none moved
    it, while the bridge recorded a stop that never happened. A contact
    across the button terminals has nothing to compare a press against.
    """
    door, clock = a_door(starts_open=True)
    await door.refresh()
    await door.press()
    clock.advance(4)
    assert (await door.refresh()).position is DoorPosition.CLOSING

    outcome = await door.press()

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.STOPPED
    assert outcome.status.direction is Direction.DOWN


async def test_a_stopped_door_reverses_on_the_next_press():
    door, clock = a_door()
    await door.refresh()
    await door.press()
    clock.advance(4)
    await door.refresh()
    await door.press()                       # stopped, heading UP

    clock.advance(SPACING)
    outcome = await door.press()

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.CLOSING, (
        "it had been going up, so the next press sends it down"
    )


async def test_a_moving_door_offers_stop_rather_than_a_direction():
    door, clock = a_door()
    await door.refresh()

    status = (await door.press()).status

    assert status.next_action is NextAction.STOP
    assert status.action_label == "Stop"
    assert status.can_press is True, "a travelling door is pressable"


async def test_a_deliberate_stop_is_not_a_fault():
    """The car colours its headline off close_failed, so this is what
    separates a calm "Stopped partway" from a red warning."""
    door, clock = a_door(starts_open=True)
    await door.refresh()
    await door.press()
    clock.advance(4)
    await door.refresh()

    status = (await door.press()).status

    assert status.position is DoorPosition.STOPPED
    assert status.label == "Stopped partway"
    assert status.close_failed is False
