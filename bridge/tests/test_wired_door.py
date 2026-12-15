"""A door that can see both ends of its own travel.

The whole reason this exists: the Meross path could not stop a closing
door, and the bridge reported that it had. Every test here is a thing
that path either got wrong or could not know at all.

The pins are the IDEAL hardware - a contact that always fires and
switches that tell the truth - because that is what is being built. A
simulation that reproduced the module's quirks would be simulating the
thing we are removing.
"""

from __future__ import annotations

import pytest

from conftest import FakeClock

from garagebridge.doorstate import Direction, DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.wired import SimulatedPins, WiredDoor

pytestmark = pytest.mark.anyio

TRAVEL = 12.0


def a_door(starts_open: bool = False) -> tuple[WiredDoor, SimulatedPins, FakeClock]:
    clock = FakeClock()
    pins = SimulatedPins(
        clock=clock, travel_seconds=TRAVEL, starts_open=starts_open
    )
    door = WiredDoor(
        pins=pins,
        clock=clock,
        open_seconds=TRAVEL,
        close_seconds=TRAVEL,
    )
    return door, pins, clock


# ------------------------------------------------- the one that matters


async def test_a_closing_door_can_be_stopped():
    """THE WHOLE REASON FOR THIS PACKAGE.

    On the Meross path this was impossible - both payload values were
    already spent on a closing door, the module dropped the press, and
    the bridge wrote "Stopped partway" over a door running to the floor.
    A dry contact has nothing to compare a press against.
    """
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()

    await door.press()                       # start it down
    clock.advance(4)
    assert (await door.refresh()).position is DoorPosition.CLOSING

    outcome = await door.press()             # stop it

    assert outcome.result is PressResult.PRESSED
    assert not pins.opener.is_moving, "the door must actually stop"
    assert 0.0 < pins.opener.travel_fraction < 1.0, "and stop part way"
    assert outcome.status.position is DoorPosition.STOPPED


async def test_it_reverses_immediately_with_no_imposed_delay():
    """No pulse spacing. The owner confirmed at the wall that this
    opener stops and reverses at once, so nothing above it invents a
    pause. Only the opener's own debounce applies."""
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()
    await door.press()
    clock.advance(4)
    await door.press()                       # stopped partway, heading DOWN

    clock.advance(0.6)                       # just past the opener's debounce
    outcome = await door.press()

    assert outcome.result is PressResult.PRESSED, "not HELD - nothing holds it"
    assert pins.opener.is_moving
    assert outcome.status.position is DoorPosition.OPENING


# ----------------------------------------------------- observed, not timed


async def test_arrival_is_a_switch_closing_not_a_timer_expiring():
    door, pins, clock = a_door()
    await door.refresh()
    await door.press()

    clock.advance(TRAVEL + 1)

    status = await door.refresh()
    assert status.position is DoorPosition.OPEN, "the top switch says so"
    assert status.next_action is NextAction.CLOSE


async def test_a_door_that_stops_short_of_the_top_is_not_called_open():
    """The obstruction-on-the-way-up case, which was INVISIBLE before.

    With one sensor a door stopped at 80% reads exactly like a door
    fully open, because both are simply not-closed and the timer has
    expired either way.
    """
    door, pins, clock = a_door()
    await door.refresh()
    await door.press()                       # on its way up
    clock.advance(4)
    pins.wall_button()                       # somebody stops it
    clock.advance(TRAVEL)

    status = await door.refresh()

    assert status.position is DoorPosition.STOPPED
    assert status.position is not DoorPosition.OPEN
    assert status.direction is Direction.UP, "it had been going up"
    assert status.next_action is NextAction.CLOSE, "so the next press closes"


async def test_an_outside_press_is_seen():
    """The wall button, the remote, and the opener's own overtime close.

    All three move the door and all three move a sensor. On the Meross
    path none of them existed until something thought to ask, which is
    how a tile came to be confidently wrong.
    """
    door, pins, clock = a_door()
    assert (await door.refresh()).position is DoorPosition.CLOSED

    pins.wall_button()                       # nobody told the bridge
    clock.advance(2)

    status = await door.refresh()
    assert status.position is DoorPosition.OPENING
    assert status.direction is Direction.UP


async def test_direction_comes_from_the_switch_it_departed():
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()

    pins.wall_button()                       # starts down, not our press
    clock.advance(2)

    assert (await door.refresh()).direction is Direction.DOWN


# ------------------------------------------------------- failures and faults


async def test_a_close_that_does_not_land_is_reported():
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()
    pins.opener.obstruct_next_close = True

    await door.press()
    clock.advance(TRAVEL * 2 + 10)

    status = await door.refresh()
    assert status.close_failed is True
    assert status.position is not DoorPosition.CLOSED


async def test_both_switches_made_at_once_is_a_wiring_fault():
    """Physically impossible, so it is not a position. A door nobody
    can place is not a door to press."""
    door, pins, clock = a_door()

    class Broken(SimulatedPins):
        @property
        def fully_open(self) -> bool:
            return True

    door, _, _ = a_door()
    clock = FakeClock()
    broken = Broken(clock=clock, travel_seconds=TRAVEL)
    door = WiredDoor(pins=broken, clock=clock)

    status = await door.refresh()

    assert status.position is DoorPosition.UNKNOWN
    assert status.can_press is False
    assert (await door.probe()).reachable is False
    assert (await door.press()).result is PressResult.OFFLINE


# ------------------------------------------------- the family's own contract


async def test_the_premise_check_still_protects_a_raised_door():
    """Identical semantics to every other door in this bridge, because
    they share PressInterlock. A driver arriving home presses OPEN out
    of habit while somebody works under a raised door."""
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()

    outcome = await door.press(intent=NextAction.OPEN, hold_seconds=3.0)

    assert outcome.result is PressResult.INTERRUPTED
    assert outcome.interruption is not None
    assert outcome.interruption.message == "Already open"
    assert not pins.opener.is_moving, "and nothing moved"


async def test_a_press_during_the_hold_is_refused_with_the_reason():
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()
    await door.press(intent=NextAction.OPEN, hold_seconds=3.0)

    outcome = await door.press(intent=NextAction.CLOSE, hold_seconds=3.0)

    assert outcome.result is PressResult.HELD
    assert outcome.seconds_remaining > 0
    assert outcome.interruption is not None


async def test_the_second_press_after_an_interruption_goes_through():
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()
    await door.press(intent=NextAction.OPEN, hold_seconds=3.0)
    clock.advance(3.1)

    outcome = await door.press(intent=NextAction.OPEN, hold_seconds=3.0)

    assert outcome.result is PressResult.PRESSED, "the informed second press"
    assert pins.opener.is_moving


async def test_a_wall_button_press_declares_nothing_and_always_goes():
    door, pins, clock = a_door(starts_open=True)
    await door.refresh()

    outcome = await door.press(intent=None)

    assert outcome.result is PressResult.PRESSED
