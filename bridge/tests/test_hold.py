"""The pause after an interruption: whose number it is, and who it binds.

The rule it exists for was specified for somebody who CANNOT SEE THE DOOR.
It has just done something they did not expect, so everything stops long
enough for them to notice. Nothing physical governs the length - no opener
and no MSG100 has an opinion about it. It is a human decision.

So the number comes from the caller, with the press. Two reasons.

It is the caller's to make. The pause is chosen by the surface a human is
looking at, and a watch or a voice assistant might reasonably want a
different one from a car.

And the caller is already counting it, because the screen flashes for
exactly that long. A second copy held on the bridge would be two numbers
obliged to agree by nothing at all - the same defect as a thirty-second
confirm window announced by a six-second toast. Sent with the press, the
flash and the lock cannot disagree.

There is NO FLOOR. A caller that asks for nothing gets nothing, and that
is its own bug. The bridge respects what it was told.

What the bridge owns is who the pause binds: everyone. It is a lock on the
door, not on a button. The app held its own button for three seconds while
the home-screen widget - which by its own admission "cannot blink or hold a
button" - could press straight through, so the same bridge refused one
surface and honoured another against the same door.
"""

from __future__ import annotations

import pytest
from conftest import BETWEEN_PRESSES, FakeClock

from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.simulated import SimulatedDoorDevice

TRAVEL = 15.0
HOLD = 3.0


def build(device, clock) -> DoorController:
    return DoorController(
        device=device,
        clock=clock,
        open_seconds=TRAVEL,
        close_seconds=TRAVEL,
        close_grace_seconds=5.0,
    )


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
    return SimulatedDoorDevice(clock=clock, travel_seconds=TRAVEL, pulses=True)


async def open_door(controller, clock) -> None:
    """Leave the door standing open, so an "open" press disagrees."""
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()


async def test_the_hold_is_the_length_the_caller_asked_for(door, clock):
    controller = build(door, clock)
    await open_door(controller, clock)

    await controller.press(NextAction.OPEN, hold_seconds=HOLD)

    clock.advance(HOLD - 0.1)
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.HELD

    clock.advance(0.2)
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.PRESSED


async def test_a_caller_that_asks_for_no_hold_gets_none(door, clock):
    """No floor, deliberately.

    The bridge does not supply a pause nobody asked for. Quietly inventing
    three seconds would be the bridge choosing a human beat on behalf of a
    surface it cannot see.
    """
    controller = build(door, clock)
    await open_door(controller, clock)

    held = await controller.press(NextAction.OPEN)
    assert held.result is PressResult.INTERRUPTED

    # Immediately. Nothing is holding.
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.PRESSED


async def test_a_different_caller_is_held_too(door, clock):
    """A lock on the door, not on the button that caused it.

    The press refused here is the second car, or the widget on the home
    screen - something that never saw the interruption at all.
    """
    controller = build(door, clock)
    await open_door(controller, clock)

    await controller.press(NextAction.OPEN, hold_seconds=HOLD)
    clock.advance(1.0)

    other = await controller.press(NextAction.CLOSE, hold_seconds=0.0)

    assert other.result is PressResult.HELD
    assert other.status.position is DoorPosition.OPEN, "nothing may move"
    # Told WHY, because it was never given the interruption in the first
    # place and has nothing else to show the person holding it.
    assert other.interruption is not None
    assert other.interruption.message == "Already open"
    assert other.seconds_remaining == pytest.approx(HOLD - 1.0)


async def test_a_refused_press_has_no_effects_at_all(door, clock):
    """The single rule everything else falls out of.

    Not a list of prohibitions - one statement. A press that was refused
    did not happen, so nothing it carried happened either.
    """
    controller = build(door, clock)
    await open_door(controller, clock)

    await controller.press(NextAction.OPEN, hold_seconds=HOLD)

    # Drumming, each press asking for a far longer pause than the one
    # running. None of it is read, because none of these presses happened.
    for _ in range(5):
        clock.advance(0.4)
        refused = await controller.press(NextAction.CLOSE, hold_seconds=30.0)
        assert refused.result is PressResult.HELD

    # 2.0s of drumming. The original three still end on time, neither
    # pushed out by the asking nor cut short by it.
    clock.advance(1.1)
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.PRESSED


async def test_a_held_press_is_not_banked(door, clock):
    """A press stored during the pause and honoured at the end IS the
    reflex the pause exists to break, arriving three seconds late."""
    controller = build(door, clock)
    await open_door(controller, clock)

    await controller.press(NextAction.OPEN, hold_seconds=HOLD)
    clock.advance(0.5)
    await controller.press(NextAction.CLOSE)

    clock.advance(HOLD)

    assert controller.status.position is DoorPosition.OPEN, "nothing replayed"


async def test_the_hold_refuses_on_the_clock_alone(door, clock):
    """Even a press that agrees with the door.

    Checking the door first would let a correct press slip through the
    pause, and the pause is not about correctness. It is about a person
    who has just been told something unexpected and has not looked up yet.
    """
    controller = build(door, clock)
    await open_door(controller, clock)

    await controller.press(NextAction.OPEN, hold_seconds=HOLD)
    clock.advance(0.5)

    # CLOSE is exactly what the door is offering. Still held.
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.HELD


async def test_held_is_distinct_from_interrupted(door, clock):
    """429, not a second 409.

    They answer different questions. Interrupted means "the door is not
    what you think". Held means "you have been told, and the pause is not
    over". A client that cannot tell them apart cannot say anything useful
    about either - it would have to draw the same thing for both.
    """
    controller = build(door, clock)
    await open_door(controller, clock)

    interrupted = await controller.press(NextAction.OPEN, hold_seconds=HOLD)
    clock.advance(0.5)
    held = await controller.press(NextAction.OPEN)

    assert interrupted.http_status == 409
    assert held.http_status == 429
    assert held.as_json()["result"] == "held"
    assert held.as_json()["secondsRemaining"] == pytest.approx(2.5)


GUARD = 2.0


async def test_the_guard_does_not_refuse_a_STOP(door, clock):
    """The guard never protected the thing it was named for.

    Its reasoning was mechanical: the opener's deceleration ramp is
    sized for a full travel, so a CLOSE beginning a few inches up runs
    out of distance before it runs out of speed. True or not, the press
    it was refusing is not a close. A press on a moving door STOPS it.

    The dangerous sequence needs three presses - open, stop, close - and
    by the third the guard has long expired. So it was blocking the one
    press that must always work and doing nothing at all about the
    reversal it was pointed at. The owner reports stopping and reversing
    this door immediately from the wall button.
    """
    controller = build(door, clock)
    await controller.refresh()

    opened = await controller.press(NextAction.OPEN, open_guard_seconds=GUARD)
    assert opened.result is PressResult.PRESSED

    clock.advance(GUARD - 0.1)
    stopped = await controller.press()

    assert stopped.result is PressResult.PRESSED, "a stop is never refused"
    assert stopped.status.position is DoorPosition.STOPPED


async def test_the_guard_is_a_standing_instruction_not_a_prediction(door, clock):
    """Sent on every press; applied only where it fits.

    The caller cannot know whether its press will start the door from
    shut - only the sensor read inside press() settles that - so it
    states the policy every time and the bridge picks the occasion.
    """
    controller = build(door, clock)
    await controller.refresh()

    # Opening from closed: the guard fits the occasion, so it is armed.
    await controller.press(NextAction.OPEN, open_guard_seconds=GUARD)

    # But it does not refuse the press that STOPS the door - see
    # test_the_guard_does_not_refuse_a_STOP.
    clock.advance(BETWEEN_PRESSES + 0.25)
    assert (await controller.press(open_guard_seconds=GUARD)).result is (
        PressResult.PRESSED
    )
    assert controller.status.position is DoorPosition.STOPPED

    # And it does not refuse the reversal either, even though that press
    # is the one its reasoning was about. Stopped partway is already off
    # the floor, so the guard declines the occasion: the same instruction
    # sent, a different answer, which is the whole claim here.
    #
    # It used to be HELD at this line, by the pulse spacing rather than
    # by the guard - one controller-wide number applied to a dry contact
    # that swallows nothing. The owner met that as a door which would
    # not reverse. See test_spacing.py.
    clock.advance(BETWEEN_PRESSES)
    assert (await controller.press(open_guard_seconds=GUARD)).result is (
        PressResult.PRESSED
    )
    assert controller.status.position is DoorPosition.CLOSING


async def test_a_press_that_asks_for_no_guard_gets_none(door, clock):
    """No floor under the GUARD. The bridge obeys the caller.

    Ask for nothing and nothing is what the bridge adds - on this
    hardware there is no second pause underneath for it to land on.

    There used to be. The caveat here read "asking for no guard buys
    nothing shorter than the spacing", because a controller-wide window
    sat under every press whatever was on the wire. That window belongs
    to the device now and a dry contact declares none, so the caller's
    nothing is honoured as nothing. A module that does swallow repeats
    still imposes its own, and that is tested against a device which
    actually has one - see test_spacing.py.
    """
    controller = build(door, clock)
    await controller.refresh()

    await controller.press(NextAction.OPEN)

    assert (await controller.press()).result is PressResult.PRESSED


async def test_the_guard_and_the_attention_beat_never_both_apply(door, clock):
    """One answers a pulse that fired, the other an interruption, and a
    press is only ever one of those."""
    controller = build(door, clock)
    await open_door(controller, clock)

    # Interrupted, so the ATTENTION beat applies and the guard does not -
    # nothing was pulsed, so nothing left the floor.
    held = await controller.press(
        NextAction.OPEN, hold_seconds=HOLD, open_guard_seconds=GUARD,
    )
    assert held.result is PressResult.INTERRUPTED

    # Three seconds, not two.
    clock.advance(GUARD + 0.1)
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.HELD

    clock.advance(HOLD - GUARD)
    assert (await controller.press(NextAction.CLOSE)).result is PressResult.PRESSED
