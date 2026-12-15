"""How long the door says it has left, and why that is not a traverse.

Stop a closing door two seconds in and it has about two seconds to climb
back. The bridge used to report a whole traverse regardless, so the screen
flashed for twelve seconds over a door that arrived in three, and the
bridge itself did not admit it had got there until eleven seconds late.

An intentional reversal is nearly always an "I did not mean that" moments
after starting, so the case that looked broken is the case that happens
most.

The estimate is DEAD RECKONING and is used for nothing else. It never
reaches next_action and never reaches the safety check. The wall button
and the remote move the door without telling the bridge, and when that
happens the worst this can do is flash for the wrong length.
"""

from __future__ import annotations

import pytest
from conftest import BETWEEN_PRESSES, FakeClock

from garagebridge.device import DoorDevice, SensorReading
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition, NextAction
from garagebridge.simulated import SimulatedDoorDevice

OPEN_SECONDS = 12.0
CLOSE_SECONDS = 11.0
GRACE = 5.0


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def door(clock: FakeClock) -> SimulatedDoorDevice:
    """Hardware that PULSES - a dry contact, not an MSG100.

    These tests are about the controller, and most of them have to be
    able to stop a door part way to get at what they are testing. A
    Meross cannot do that at all, which is its own fault and is pinned
    where it belongs: see test_presses.py and
    test_controller.test_a_door_on_its_way_down_cannot_be_interrupted.
    """
    return SimulatedDoorDevice(clock=clock, travel_seconds=OPEN_SECONDS, pulses=True)


def build(device, clock) -> DoorController:
    return DoorController(
        device=device,
        clock=clock,
        open_seconds=OPEN_SECONDS,
        close_seconds=CLOSE_SECONDS,
        close_grace_seconds=GRACE,
    )


async def opened(controller, clock):
    """A door standing fully open, by the bridge's own reckoning."""
    await controller.refresh()
    await controller.press()
    clock.advance(OPEN_SECONDS + 1)
    await controller.refresh()


async def test_a_full_open_still_takes_a_full_traverse(door, clock):
    controller = build(door, clock)
    await controller.refresh()

    status = (await controller.press()).status

    assert status.position is DoorPosition.OPENING
    assert status.travel_seconds == pytest.approx(OPEN_SECONDS)


async def test_a_reversal_only_promises_the_distance_it_has_to_cover(door, clock):
    controller = build(door, clock)
    await opened(controller, clock)

    await controller.press()  # start closing
    clock.advance(2.5)
    await controller.press()  # stop it, about a fifth of the way down
    clock.advance(BETWEEN_PRESSES)    # a pulse needs room; see the controller
    reversal = (await controller.press()).status

    assert reversal.position is DoorPosition.OPENING
    # 2.5s of closing is 2.5/11 of the way down; climbing back at the
    # opening speed costs that fraction of 12 seconds, not all of it.
    assert reversal.travel_seconds == pytest.approx(2.5 / CLOSE_SECONDS * OPEN_SECONDS)
    assert reversal.travel_seconds < 3.0


async def test_the_bridge_believes_its_own_estimate(door, clock):
    """The trap this change could have walked into.

    If the estimate handed out were short while arrival were still judged
    by a full traverse, a client reading when it was told to would find
    the door still moving and schedule another read on the same short
    interval. That is a polling loop assembled from two numbers nobody
    obliged to agree - and this project does not poll.
    """
    controller = build(door, clock)
    await opened(controller, clock)

    await controller.press()
    clock.advance(2.5)
    await controller.press()
    clock.advance(BETWEEN_PRESSES)
    promised = (await controller.press()).status.travel_seconds

    # Exactly what a client does: wait the number it was given, then look.
    clock.advance(promised)
    assert (await controller.refresh()).position is DoorPosition.OPEN


async def test_a_door_whose_position_is_unknown_promises_a_full_traverse(clock):
    """No honest idea where it is, so no clever estimate.

    A close that never completed leaves the door somewhere nobody can
    name. Guessing would make the figure confidently wrong rather than
    merely absent.
    """

    class StuckOpenDoor(DoorDevice):
        async def read(self) -> SensorReading:
            return SensorReading(fully_closed=False)

        async def request(self, target: DoorPosition) -> None:
            return None

    controller = build(StuckOpenDoor(), clock)
    await controller.refresh()
    await controller.press(NextAction.CLOSE)
    clock.advance(CLOSE_SECONDS + GRACE + 1)
    status = await controller.refresh()
    assert status.close_failed is True

    # Second press is the confirming one; it is not held because no hold
    # was asked for.
    await controller.press(NextAction.CLOSE)
    moving = (await controller.press(NextAction.CLOSE)).status
    assert moving.travel_seconds in (
        pytest.approx(OPEN_SECONDS),
        pytest.approx(CLOSE_SECONDS),
    )


async def test_the_estimate_never_collapses_to_nothing(door, clock):
    """A door caught a hair from the end still flashes long enough to see.

    This test needs two pulses closer together than any swallowing
    module would accept, because that is the only way to produce a
    hair's travel - and it is about the FLOOR under a travel estimate,
    not about the spacing, which has tests of its own.

    It used to ask the controller for `pulse_spacing_seconds=0.0` to get
    that. The argument is gone and nothing replaced it: the window
    belongs to the device now, and this fixture's device is a dry
    contact, which declares none. The test gets what it always wanted by
    saying nothing at all.
    """
    controller = DoorController(
        device=door,
        clock=clock,
        open_seconds=OPEN_SECONDS,
        close_seconds=CLOSE_SECONDS,
        close_grace_seconds=GRACE,
    )
    await controller.refresh()

    await controller.press()      # opening
    # Far enough that the reed switch has let go. Any less and the sensor
    # still reports shut, and the next press is a fresh open rather than
    # a reversal - which is the hardware's behaviour, not a quirk here.
    clock.advance(0.3)
    await controller.press()      # stopped, barely off the floor
    reversal = (await controller.press()).status

    assert reversal.position is DoorPosition.CLOSING
    assert reversal.travel_seconds >= 1.0


async def test_a_closed_door_resets_the_reckoning(door, clock):
    """The reed switch is the one thing actually observed, so it wins."""
    controller = build(door, clock)
    await opened(controller, clock)

    await controller.press()
    clock.advance(CLOSE_SECONDS + 1)
    assert (await controller.refresh()).position is DoorPosition.CLOSED

    # From shut, the next open is a whole traverse again - whatever the
    # reckoning had drifted to on the way down.
    status = (await controller.press()).status
    assert status.travel_seconds == pytest.approx(OPEN_SECONDS)
