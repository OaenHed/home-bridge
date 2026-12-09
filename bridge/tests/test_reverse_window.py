"""A door stopped part way cannot be reversed immediately.

Not by the opener - from the wall button the same door stops and
reverses at once. By the MSG100, which takes a state rather than a
button press and fires the relay only when that state CHANGES. The
press that stops a rising door sends "closed"; the press that would
then reverse it sends "closed" again, and a repeat inside the module's
own door timer is simply dropped.

The bridge cannot see that happen - the only feedback is a reed switch
reporting shut or not-shut, much later - so the press was sent,
assumed, and recorded. That is how a tile came to read "Stopped
partway" about a door that had already closed.

So the bridge says how long that press will go on being pointless, and
the control greys itself for exactly that long. One number, known where
the hardware is known.
"""

from __future__ import annotations

import pytest

from conftest import FakeClock

from garagebridge.controller import DoorController
from garagebridge.doorstate import DoorPosition
from garagebridge.simulated import SimulatedDoorDevice

pytestmark = pytest.mark.anyio


def a_door(clock: FakeClock, window: float = 5.0) -> DoorController:
    return DoorController(
        device=SimulatedDoorDevice(clock=clock, travel_seconds=12.0),
        clock=clock,
        open_seconds=12.0,
        close_seconds=11.0,
        module_window_seconds=window,
    )


async def test_a_shut_door_withholds_nothing():
    clock = FakeClock()
    door = a_door(clock)

    assert (await door.refresh()).withheld_seconds == 0.0


async def test_the_stop_is_never_withheld():
    """It is the opposite of what the module was last told, so it
    lands - and a door you cannot halt is worse than any of this."""
    clock = FakeClock()
    door = a_door(clock)
    await door.refresh()

    await door.press()          # off the floor: sends OPEN
    clock.advance(1.0)

    status = (await door.refresh()).withheld_seconds
    assert status == 0.0, "stopping must always be available"


async def test_the_reverse_after_a_stop_is_withheld_for_the_window():
    clock = FakeClock()
    door = a_door(clock, window=5.0)
    await door.refresh()

    await door.press()          # opening   - sends OPEN
    clock.advance(6.0)
    await door.press()          # stopped   - sends CLOSED
    clock.advance(1.0)

    # The next press would send CLOSED again, which the module drops.
    assert (await door.refresh()).withheld_seconds == pytest.approx(4.0, abs=0.1)


async def test_it_counts_down_and_reaches_zero():
    clock = FakeClock()
    door = a_door(clock, window=5.0)
    await door.refresh()

    await door.press()
    clock.advance(6.0)
    await door.press()

    clock.advance(4.9)
    assert (await door.refresh()).withheld_seconds > 0.0

    clock.advance(0.2)
    assert (await door.refresh()).withheld_seconds == 0.0


async def test_nothing_is_withheld_before_anything_has_been_sent():
    # A bridge that has just started has told the module nothing, so it
    # has no reason to believe a press would be dropped.
    clock = FakeClock()
    door = a_door(clock)

    assert (await door.refresh()).withheld_seconds == 0.0


async def test_the_figure_reaches_the_caller():
    clock = FakeClock()
    door = a_door(clock, window=5.0)
    await door.refresh()
    await door.press()
    clock.advance(6.0)
    await door.press()
    clock.advance(1.0)

    payload = (await door.refresh()).as_json()
    assert payload["withheldSeconds"] == pytest.approx(4.0, abs=0.1)


async def test_a_door_that_was_never_told_the_window_withholds_nothing():
    """The default is "not known", and not-known greys nothing.

    Nothing can read this setting off the module; it lives behind a
    slider in the vendor's app. So a default is a guess, and a guess
    here is acted on - it locks the button. The factory figure sat in
    this position for a day and greyed a button for fifteen seconds
    after every stop, over a module its owner had set to five.

    This is the reverse-after-a-stop that the window exists for. With
    no window configured it is offered anyway: it may be dropped by the
    module, which is exactly the behaviour there was before the window
    was a concept, and is a fault with a known cause. A button that
    locks itself on a number nobody entered is a new fault, invented
    here.
    """
    clock = FakeClock()
    door = DoorController(
        device=SimulatedDoorDevice(clock=clock, travel_seconds=12.0),
        clock=clock,
    )

    await door.press()                      # open from shut
    clock.advance(3.0)
    await door.press()                      # stop it part way
    clock.advance(1.0)

    assert (await door.refresh()).withheld_seconds == 0.0
