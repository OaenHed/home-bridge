"""Whose window it is, and what happens to a press inside one.

Distinct from the pause in test_hold.py, and the distinction is the
point. That one is a human decision, chosen by the surface somebody is
looking at, with no floor. This one is a fact about HARDWARE: some
device on the end of the wire swallows a command arriving on the heels
of the last, and the bridge cannot see that happen. A pulse is fire and
forget; the only feedback is a reed switch reporting shut or not-shut,
much later.

**What went wrong without it.** A real door, 4 December:

    22:48:12  closed  -> opening     (press)
    22:48:16  opening -> stopped     (press, 4s later)
    22:48:17  stopped -> closing     (press, 1.0s later)
    22:48:30  close did not complete

That third command was swallowed. The bridge assumed it had landed - see
_apply_expected_effect - and spent thirteen seconds describing a door
that had not moved since the stop, then invented a failed close, turned
the tile red, and declined to promise a direction, which left the app
re-reading instead of pressing. One swallowed command, four wrong
answers downstream.

**And what went wrong WITH it.** The window was a DoorController
constant, so it was applied to every door the bridge drove. The
swallowing was later attributed to the MSG100, not to the opener - and
the owner, on a Chamberlain reached through a dry contact, met the
leftover as a door that would not reverse:

    08:18:47  closed  -> opening     (press, guarded 2.0s)
    08:18:53  opening -> stopped     (press)
    08:18:55  held, "0.0s left"      (press to reverse, 1.456s later)

Refused with 44ms of a window to run, on hardware with no window at all.
"Reversing shouldn't be blocked since the Chamberlain opener doesn't
impose this restriction" - and nor should anything acting for it.

So these tests come in two halves, and the fixtures are the whole
distinction: what a device that swallows gets, and what one that does
not gets, which is nothing.
"""

from __future__ import annotations

import pytest
from conftest import FakeClock

from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition
from garagebridge.garagedoor import PressResult
from garagebridge.meross import PULSE_SPACING_SECONDS as SPACING
from garagebridge.simulated import OPENER_DEBOUNCE_SECONDS, SimulatedDoorDevice

TRAVEL = 15.0


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def door(clock) -> SimulatedDoorDevice:
    """A dry contact on a Chamberlain. Declares no window, and has none.

    What the bridge is actually wired to once the GPIO board goes in,
    and what the simulated door has been since 133cac2. Every test using
    this fixture is asking "does the bridge invent a restriction", and
    the answer has to be no.

    It PULSES, which is also what lets these tests stop a door part way
    to get at what they are testing. A Meross cannot do that at all,
    which is its own fault and is pinned where it belongs: see
    test_presses.py and
    test_controller.test_a_door_on_its_way_down_cannot_be_interrupted.
    """
    return SimulatedDoorDevice(clock, travel_seconds=TRAVEL, pulses=True)


@pytest.fixture
def swallows(clock) -> SimulatedDoorDevice:
    """A module that eats a quick repeat, and says so.

    Still pulsing, so a door can be stopped part way and reversed -
    otherwise there is no sequence to test. The real MSG100 is both
    things at once and that is why it was so expensive: it swallows
    repeats AND cannot interrupt a travel, so every attempt to study one
    fault ran into the other.

    The figure is the Meross's own, imported rather than retyped. A test
    asserting 1.5 against a device that returns something else would be
    asserting fiction.
    """
    return SimulatedDoorDevice(
        clock,
        travel_seconds=TRAVEL,
        pulses=True,
        pulse_spacing_seconds=SPACING,
    )


def build(device, clock) -> DoorController:
    return DoorController(
        device=device, clock=clock,
        open_seconds=TRAVEL, close_seconds=TRAVEL,
    )


# -- a door that reverses, which is nearly all of them -----------------


async def test_a_stopped_door_reverses_at_once_on_a_dry_contact(door, clock):
    """THE test now. The owner's sequence, start to finish, unrefused.

    Open, stop part way, close - with the same 1.456s between the stop
    and the reversal that the real one had. Every press lands, and the
    bridge believes the door is closing because it IS.

    This exact sequence was HELD, "0.0s left", on 2026-12-15. Nothing
    about the hardware changed; the bridge was applying one module's
    swallowing window to a dry contact that has none.
    """
    controller = build(door, clock)
    await controller.refresh()

    opened = await controller.press()
    assert opened.result is PressResult.PRESSED
    assert controller.status.position is DoorPosition.OPENING

    clock.advance(6.0)
    stopped = await controller.press()
    assert stopped.result is PressResult.PRESSED
    assert controller.status.position is DoorPosition.STOPPED

    clock.advance(1.456)
    reversed_it = await controller.press()

    assert reversed_it.result is PressResult.PRESSED, (
        "a Chamberlain reverses out of a stop immediately, and the "
        "bridge may not invent a restriction on its behalf"
    )
    assert controller.status.position is DoorPosition.CLOSING
    assert door.is_moving is True


async def test_nothing_on_a_dry_contact_is_ever_spaced(door, clock):
    """Not "the window is short" - there is no window.

    Pressed as fast as the opener's own debounce allows, every press
    gets through. A figure that merely got smaller would come back the
    next time somebody thought a door needed protecting from its owner.
    """
    controller = build(door, clock)
    await controller.refresh()

    for _ in range(4):
        outcome = await controller.press()
        assert outcome.result is PressResult.PRESSED, (
            f"refused at {clock.monotonic()}, so a window exists after all"
        )
        clock.advance(OPENER_DEBOUNCE_SECONDS + 0.01)


# -- a module that swallows a repeat, which is only the MSG100 ---------


async def test_a_press_inside_the_spacing_never_reaches_a_swallowing_module(
    swallows, clock
):
    """Not "is refused" - "does not move the door, and says so"."""
    controller = build(swallows, clock)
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
    assert swallows.is_moving is False


async def test_the_refusal_says_how_long_is_left(swallows, clock):
    """So a surface can draw the wait rather than guess at it."""
    controller = build(swallows, clock)
    await controller.refresh()

    # Stop it first: the spacing never refuses a STOP, so the press
    # being measured here has to be the reversal after one.
    await controller.press()
    clock.advance(SPACING)
    await controller.press()

    clock.advance(0.5)
    outcome = await controller.press()

    assert outcome.result is PressResult.HELD
    assert outcome.seconds_remaining == pytest.approx(SPACING - 0.5)


async def test_once_the_spacing_is_out_the_press_goes_through(swallows, clock):
    controller = build(swallows, clock)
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


async def test_the_spacing_is_the_device_s_own_and_not_the_caller_s(
    swallows, clock
):
    """A caller cannot shorten it by asking for no guard.

    The guard is the caller's to set and has no floor - see test_hold.
    This is not that. No surface knows what a module's input will
    swallow, and none of them should be asked.

    Nor is it the CONTROLLER's any more, which is the other half of the
    same principle and is what this file's note is about. One number
    for every door was a different way of answering a hardware question
    somewhere other than at the hardware.
    """
    controller = build(swallows, clock)
    await controller.refresh()

    await controller.press(open_guard_seconds=0.0)

    assert (await controller.press(open_guard_seconds=0.0)).result is PressResult.HELD


async def test_the_open_guard_no_longer_refuses_anything(door, clock):
    """It is inert, and that is a finding rather than a regression.

    The guard arms on exactly one press - the one that opens a SHUT
    door - and its reasoning was about the CLOSE that might follow a few
    inches off the floor. But the press that follows an opening is a
    STOP, which is never refused, and the press after THAT re-arms the
    spacing from scratch. So there is no press left for the guard to
    hold.

    It was never protecting the reversal it named. Removing it from the
    bridge, from GarageDoor.press and from the client that sends it on
    every press is pending - see docs/MEROSS-REPLACEMENT.md. Until then
    this records that the parameter is accepted and does nothing, so
    nobody reads the signature and believes otherwise.

    On this fixture there is now no spacing for it to be measured
    against either, so it is inert twice over. Note that the CLIENT
    still sits out its two seconds locally and greys the tile while it
    does - the bridge refusing nothing is not the same as the owner
    being able to press. See Pulsing.travelled.
    """
    controller = build(door, clock)
    await controller.refresh()

    guard = SPACING * 4
    await controller.press(open_guard_seconds=guard)

    clock.advance(OPENER_DEBOUNCE_SECONDS + 0.1)
    stopped = await controller.press(open_guard_seconds=guard)
    assert stopped.result is PressResult.PRESSED, "a stop is never refused"

    clock.advance(OPENER_DEBOUNCE_SECONDS + 0.1)
    reversed_it = await controller.press(open_guard_seconds=guard)
    assert reversed_it.result is PressResult.PRESSED, (
        "and nothing else holds a reversal back either - the guard "
        "outlives nothing"
    )


async def test_the_simulated_opener_swallows_a_pulse_that_comes_too_soon(door, clock):
    """The hardware behaviour, reproduced where it can be exercised.

    Driven straight at the device, not through the controller, because
    a swallowed pulse has to exist somewhere for the handling of one to
    be testable at all.

    Read it as a fixture of the SIMULATOR rather than as a fact about
    any opener. It models the original theory - that the logic board
    eats a quick repeat - which was later attributed to the MSG100
    instead, and the owner reports the real opener reversing
    immediately. See OPENER_DEBOUNCE_SECONDS.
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


async def test_a_swallowing_module_waits_longer_than_the_opener_does():
    """The margin, stated rather than left to two numbers drifting.

    Where a window applies at all, it has to outlast the debounce
    beneath it: a press admitted on the exact boundary would be one the
    opener might still eat. The two used to be one number divided by
    three, which guaranteed this and meant nothing; they are
    independent now, so it is worth asserting.
    """
    assert SPACING > OPENER_DEBOUNCE_SECONDS


async def test_a_dry_contact_declares_no_window_at_all(door, swallows):
    """The fixtures' own claim, before any press is sent through them.

    Asserted because every test above rests on it, and because it is the
    one line that says which device the bridge was wrong about. A door
    is a door; the window belongs to whatever the bridge is holding.
    """
    assert door.pulse_spacing_seconds == 0.0
    assert swallows.pulse_spacing_seconds == SPACING
