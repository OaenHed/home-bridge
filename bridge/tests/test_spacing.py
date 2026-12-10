"""The pause every pulse earns, and the fault it exists to stop.

Distinct from the pause in test_hold.py, and the distinction is the
point. That one is a human decision, chosen by the surface somebody is
looking at, with no floor. This one is a fact about hardware: an
opener's logic board ignores a trigger arriving on the heels of the
last, and the bridge cannot see that happen. A pulse is fire and
forget; the only feedback is a reed switch reporting shut or not-shut,
much later.

**What went wrong without it.** A real door, 4 December:

    22:48:12  closed  -> opening     (press)
    22:48:16  opening -> stopped     (press, 4s later)
    22:48:17  stopped -> closing     (press, 1.0s later)
    22:48:30  close did not complete

The opener ignored that third pulse. The bridge assumed it had landed -
see _apply_expected_effect - and spent thirteen seconds describing a
door that had not moved since the stop, then invented a failed close,
turned the tile red, and declined to promise a direction, which left the
app re-reading instead of pressing. One swallowed pulse, four wrong
answers downstream.

The bridge cannot detect that. What it can do is not create it.
"""

from __future__ import annotations

import pytest
from conftest import FakeClock

from garagebridge.door_controller import DEFAULT_PULSE_SPACING_SECONDS as SPACING
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition
from garagebridge.garagedoor import PressResult
from garagebridge.simulated import OPENER_DEBOUNCE_SECONDS, SimulatedDoorDevice

TRAVEL = 15.0


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def door(clock) -> SimulatedDoorDevice:
    """Hardware that PULSES - a dry contact, not an MSG100.

    These tests are about the controller, and most of them have to be
    able to stop a door part way to get at what they are testing. A
    Meross cannot do that at all, which is its own fault and is pinned
    where it belongs: see test_presses.py and
    test_controller.test_a_door_on_its_way_down_cannot_be_interrupted.
    """
    return SimulatedDoorDevice(clock, travel_seconds=TRAVEL, pulses=True)


def build(device, clock) -> DoorController:
    return DoorController(
        device=device, clock=clock,
        open_seconds=TRAVEL, close_seconds=TRAVEL,
    )


async def test_a_press_inside_the_spacing_never_reaches_the_opener(door, clock):
    """THE test. Not "is refused" - "does not move the door"."""
    controller = build(door, clock)
    await controller.refresh()

    await controller.press()
    clock.advance(5)
    await controller.press()              # stopped partway
    assert controller.status.position is DoorPosition.STOPPED

    clock.advance(1.0)                    # the real sequence's gap
    outcome = await controller.press()

    assert outcome.result is PressResult.HELD
    # The door did not move, and - the part that matters - the bridge is
    # not claiming it did. Before the spacing existed this read CLOSING.
    assert controller.status.position is DoorPosition.STOPPED
    assert door.is_moving is False


async def test_the_refusal_says_how_long_is_left(door, clock):
    """So a surface can draw the wait rather than guess at it."""
    controller = build(door, clock)
    await controller.refresh()

    await controller.press()
    clock.advance(0.5)
    outcome = await controller.press()

    assert outcome.result is PressResult.HELD
    assert outcome.seconds_remaining == pytest.approx(SPACING - 0.5)


async def test_once_the_spacing_is_out_the_press_goes_through(door, clock):
    controller = build(door, clock)
    await controller.refresh()

    await controller.press()
    clock.advance(5)
    await controller.press()              # stopped partway
    clock.advance(SPACING)

    outcome = await controller.press()

    # The SPACING is what this test is about, and it is out, so the
    # press is issued rather than held. Whether the module acts on it is
    # a different question with a different owner - this particular one
    # repeats the command that stopped the door, so the simulated module
    # sits on it. See SimulatedDoorDevice.request.
    assert outcome.result is PressResult.PRESSED
    assert controller.status.position is DoorPosition.CLOSING


async def test_the_spacing_is_the_bridge_s_own_and_not_the_caller_s(door, clock):
    """A caller cannot shorten it by asking for no guard.

    The guard is the caller's to set and has no floor - see test_hold.
    This is not that. No surface knows what an opener's input will
    swallow, and none of them should be asked.
    """
    controller = build(door, clock)
    await controller.refresh()

    await controller.press(open_guard_seconds=0.0)

    assert (await controller.press(open_guard_seconds=0.0)).result is PressResult.HELD


async def test_a_longer_guard_still_wins(door, clock):
    """Two reasons, one mechanism, and the longer one holds.

    The guard exists so a door lifted off the floor is not reversed into
    the concrete. It is longer than the spacing, and the spacing must not
    quietly shorten it.
    """
    controller = build(door, clock)
    await controller.refresh()

    guard = SPACING * 2
    await controller.press(open_guard_seconds=guard)
    clock.advance(SPACING + 0.1)

    assert (await controller.press()).result is PressResult.HELD


async def test_the_simulated_opener_swallows_a_pulse_that_comes_too_soon(door, clock):
    """The hardware behaviour, reproduced where it can be exercised.

    Driven straight at the device, not through the controller, because
    the controller now refuses to produce this - which is the whole
    point of it. The simulator keeps the fault so the fix has something
    to be a fix FOR.
    """
    await door.request(DoorPosition.OPEN)     # off the floor
    clock.advance(5)
    await door.request(DoorPosition.CLOSED)   # stops it, partway
    assert door.is_moving is False

    clock.advance(OPENER_DEBOUNCE_SECONDS / 2)
    await door.request(DoorPosition.OPEN)     # too soon: swallowed

    assert door.is_moving is False

    clock.advance(OPENER_DEBOUNCE_SECONDS)
    await door.request(DoorPosition.CLOSED)

    assert door.is_moving is True


async def test_the_bridge_waits_longer_than_the_opener_swallows(door, clock):
    """The margin, stated rather than left to two numbers drifting.

    If the spacing were ever shortened to the debounce, a press admitted
    on the exact boundary would be a press the opener might still eat.
    """
    assert SPACING > OPENER_DEBOUNCE_SECONDS
