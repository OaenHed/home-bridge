"""The safety check: a press says what it is FOR, and the door can disagree.

The hazard is habit. Somebody is working in the garage with the door up. A
driver gets home and presses the garage button, because that is what you do
when you get home. The screen may be perfectly correct and may well read
"Close" - the press is still wrong, because the person pressing it wanted
the door open and it already is. Honouring it brings the door down on
whoever is under it, and a ladder straddling the safety beam is enough to
stop the beam saving them.

So the premise sent is what the caller is OFFERING to do - which is what
it believes about the door, expressed as an action. When that matches the
real door the press behaves exactly like the wall button always has. The
car arriving home offers "open" because it believes the door shut, and a
door that is NOT shut fails that premise, so nothing is pulsed.

Closing is not two presses. An app that knows the door is open offers
"close", which matches, and closes it on one.

The caller's own idea of where the door is plays no part. It was tried and
removed: a door that is not closed already fails the open precondition, and
a door that IS closed is safe to open whatever the caller believed, so the
only presses it could ever have stopped were correct ones.

The second press always goes through. That is not a weakness in the check,
it is the point of it: the driver has now been told the door is open and
pressed anyway.
"""

from __future__ import annotations

import pytest
from conftest import FakeClock

from garagebridge.device import DoorDevice, SensorReading
from garagebridge.door_controller import DEFAULT_PULSE_SPACING_SECONDS as SPACING
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.simulated import SimulatedDoorDevice

TRAVEL = 15.0
GRACE = 5.0


def build(device, clock) -> DoorController:
    return DoorController(
        device=device,
        clock=clock,
        open_seconds=TRAVEL,
        close_seconds=TRAVEL,
        close_grace_seconds=GRACE,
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


async def test_matching_intent_presses_normally(door, clock):
    controller = build(door, clock)
    await controller.refresh()

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.result is PressResult.PRESSED
    assert outcome.interruption is None
    assert outcome.status.position is DoorPosition.OPENING


async def test_no_intent_still_always_presses(door, clock):
    """The old client, and the wall button itself, are never refused."""
    controller = build(door, clock)
    await controller.refresh()

    outcome = await controller.press()

    assert outcome.result is PressResult.PRESSED


async def test_someone_is_in_the_garage(door, clock):
    """The hazard case, exactly.

    The door is open because a person is working under it. The driver
    arrives and presses out of habit. Note what is NOT wrong here: the
    bridge knows the door is open, the app knows the door is open, nothing
    is stale. The press is wrong anyway, and this is the test that says so.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()          # opening
    clock.advance(TRAVEL + 1)
    await controller.refresh()        # open

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.result is PressResult.INTERRUPTED
    assert outcome.interruption.message == "Already open"
    # Nothing moved. That is the whole safety claim.
    assert outcome.status.position is DoorPosition.OPEN


async def test_an_up_to_date_caller_closes_in_one_press(door, clock):
    """The wall button, unchanged, whenever the caller is right.

    This is the test that stops the safety check turning into a
    confirmation dialog. A caller showing "Open" offers "close", the door
    really is open, and the press goes straight through. Closing is NOT
    two presses; it is two presses only when we were wrong about the door.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    status = await controller.refresh()

    # The caller is up to date and is offering exactly this.
    assert status.next_action is NextAction.CLOSE

    outcome = await controller.press(NextAction.CLOSE)

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.CLOSING


async def test_a_stale_caller_is_held(door, clock):
    """The ladder case, and the only case that costs an extra press.

    The car arrived believing the door shut - either it had read nothing
    and assumed so, or what it last read is now out of date - so it offers
    "open". The door is up, with somebody under it. Nothing is pulsed.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.result is PressResult.INTERRUPTED
    assert outcome.status.position is DoorPosition.OPEN


async def test_interrupt_offers_the_action_that_will_actually_happen(door, clock):
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.interruption.recovery_action is NextAction.CLOSE
    assert outcome.interruption.recovery_label == "Push again to close"


async def test_pressing_again_goes_through(door, clock):
    """The confirmation. An interrupt that could not be overridden would
    strand the driver the first time our inference was wrong."""
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    # Neither press asks for a hold, so there is none. The bridge does not
    # supply one of its own - see test_a_caller_that_asks_for_no_hold_gets_none.
    first = await controller.press(NextAction.OPEN)
    second = await controller.press(NextAction.CLOSE)

    assert first.result is PressResult.INTERRUPTED
    assert second.result is PressResult.PRESSED
    assert second.status.position is DoorPosition.CLOSING


async def test_confirmation_expires(door, clock):
    """Walking away and coming back is a fresh decision, not a confirmed one."""
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    held = await controller.press(NextAction.OPEN)
    # Past the window the interruption itself advertised. Taking the
    # number from the offer rather than restating it here is the same
    # discipline the screen follows: one number, one owner. A test that
    # hardcodes 31 passes while the app shows a window that already shut.
    clock.advance(held.interruption.confirm_seconds + 1.0)
    again = await controller.press(NextAction.OPEN)

    assert again.result is PressResult.INTERRUPTED


async def test_a_moving_door_is_offered_stop_not_close(door, clock):
    """The recovery label has to be true. A door caught mid-travel stops."""
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(2.0)
    await controller.refresh()

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.interruption.message == "Already opening"
    assert outcome.interruption.recovery_action is NextAction.STOP
    assert outcome.interruption.recovery_label == "Push again to stop"


class StuckOpenDoor(DoorDevice):
    """A door that never reports closed, however often it is asked to.

    An obstruction, or a opener that reversed. This is the state the
    controller cannot reason about, and the one worth testing: after a close
    that did not complete it has no idea which way the next pulse goes.
    """

    def __init__(self) -> None:
        self.requests: list[DoorPosition] = []

    async def read(self) -> SensorReading:
        return SensorReading(fully_closed=False)

    async def request(self, position: DoorPosition) -> None:
        self.requests.append(position)


async def test_unverifiable_door_interrupts_then_allows(clock):
    """A door we have lost track of warns once and is then operable.

    Refusing outright would make a door whose state we cannot confirm
    impossible to shut, which is a worse failure than the one being
    prevented.
    """
    device = StuckOpenDoor()
    controller = build(device, clock)

    await controller.refresh()
    await controller.press(NextAction.CLOSE)
    clock.advance(TRAVEL + GRACE + 1)
    status = await controller.refresh()
    assert status.close_failed is True
    assert status.next_action is NextAction.UNKNOWN

    first = await controller.press(NextAction.CLOSE)
    second = await controller.press(NextAction.CLOSE)

    assert first.result is PressResult.INTERRUPTED
    # No direction history, so the recovery falls back to what the pulse
    # really asks the MSG100 for: close anything the sensor does not report
    # as shut.
    assert first.interruption.recovery_label == "Push again to close"
    assert second.result is PressResult.PRESSED


async def test_a_door_stopped_partway_accepts_the_offer_it_made(door, clock):
    """The regression that started as "it interrupts every time".

    A door stopped partway offers "open" or "close" depending on which way
    it was last travelling. An earlier version checked the intent against a
    table of required POSITIONS instead, which said "open" needs a CLOSED
    door - so the bridge rejected the very action it had just advertised.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()              # opening
    clock.advance(5)
    await controller.press()              # stopped partway
    clock.advance(SPACING)                # a pulse needs room; see the controller
    status = await controller.refresh()

    assert status.position is DoorPosition.STOPPED
    offered = status.next_action
    assert offered is NextAction.CLOSE    # it was going up, so it comes down

    outcome = await controller.press(offered)

    assert outcome.result is PressResult.PRESSED


async def test_a_press_mid_travel_stops_the_door(door, clock):
    """Pressing while it moves stops it, and the next press reverses.

    Not a decision this code makes - it is what the opener does with a
    pulse, and the whole model exists to describe it rather than fight it.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(5)
    assert (await controller.refresh()).position is DoorPosition.OPENING

    outcome = await controller.press(NextAction.STOP)

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.STOPPED
    assert door.is_moving is False
    # Stopped on the way UP, so the next pulse takes it down.
    assert outcome.status.next_action is NextAction.CLOSE


async def test_stopping_a_close_reverses_upward(door, clock):
    """The one case where "always close next" is not what happens.

    The opener alternates. A door stopped on the way DOWN goes back UP on
    the next pulse, so the next press is honestly offered as "open". We
    cannot choose direction - the MSG100 only chooses whether to pulse.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()              # opening
    clock.advance(TRAVEL + 1)
    await controller.refresh()            # open
    await controller.press()              # closing
    clock.advance(5)
    assert (await controller.refresh()).position is DoorPosition.CLOSING

    outcome = await controller.press(NextAction.STOP)

    assert outcome.status.position is DoorPosition.STOPPED
    assert outcome.status.next_action is NextAction.OPEN


async def test_the_offer_states_how_long_it_stands(door, clock):
    """The window and the message the screen shows are one number.

    They were two: a thirty-second window on the bridge and a six-second
    toast in the app. The offer therefore outlived its own notice, or - had
    either been retuned - the notice could outlive the offer, inviting a
    press into a window that had closed and answering it with a second
    interruption that explained nothing.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    outcome = await controller.press(NextAction.OPEN)

    assert outcome.interruption.confirm_seconds == controller.confirm_seconds
    # Long enough to read a warning, decide, and reach for a screen.
    assert outcome.interruption.confirm_seconds >= 60.0
    assert outcome.interruption.as_json()["confirmSeconds"] == pytest.approx(
        controller.confirm_seconds
    )

