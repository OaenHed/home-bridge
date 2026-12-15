from __future__ import annotations

import pytest
from conftest import BETWEEN_PRESSES, FakeClock

from garagebridge.device import DeviceUnreachable, DoorDevice, SensorReading
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import Direction, DoorPosition, NextAction
from garagebridge.garagedoor import PressResult
from garagebridge.simulated import SimulatedDoorDevice

TRAVEL = 15.0
GRACE = 5.0
# Long enough that the simulated module has settled back onto its reed
# switch and will act on a command it has already been given. See
# SimulatedDoorDevice.request.
WINDOW = 25.0


def build(device: DoorDevice, clock: FakeClock) -> DoorController:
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
    return SimulatedDoorDevice(clock=clock, travel_seconds=TRAVEL)


# -- the four states a wall button cycles through -------------------------


async def test_closed_door_offers_to_open(door, clock):
    controller = build(door, clock)
    status = await controller.refresh()

    assert status.position is DoorPosition.CLOSED
    assert status.next_action is NextAction.OPEN
    assert status.action_label == "Open"
    assert status.can_press is True


async def test_press_when_closed_starts_opening(door, clock):
    controller = build(door, clock)
    await controller.refresh()

    outcome = await controller.press()

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.OPENING
    # Nothing is offered while it travels. An MSG100 cannot reach a
    # moving door - see garagebridge.presses - and this used to say
    # "Stop" over a button that did nothing.
    assert outcome.status.next_action is NextAction.UNKNOWN
    assert outcome.status.can_press is False


async def test_a_door_on_its_way_up_cannot_be_interrupted(door, clock):
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()

    clock.advance(5)
    await controller.refresh()
    outcome = await controller.press()

    assert outcome.result is PressResult.UNREACHABLE_WHILE_MOVING
    assert door.is_moving is True, "nothing was sent, so nothing changed"
    assert outcome.status.position is DoorPosition.OPENING


async def test_press_when_open_starts_closing(door, clock):
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()

    clock.advance(TRAVEL + 1)
    status = await controller.refresh()
    assert status.position is DoorPosition.OPEN
    assert status.next_action is NextAction.CLOSE

    outcome = await controller.press()
    assert outcome.status.position is DoorPosition.CLOSING
    assert outcome.status.next_action is NextAction.UNKNOWN


async def test_a_door_on_its_way_down_cannot_be_interrupted(door, clock):
    """THE ONE THAT COST A DOOR.

    This asserted a stop for months, and the real door never did it:
    the module drops the only commands available to a closing door, so
    the press that was supposed to halt it did nothing while the bridge
    recorded STOPPED and the door ran to the floor.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()
    await controller.press()

    clock.advance(5)
    await controller.refresh()
    outcome = await controller.press()

    assert outcome.result is PressResult.UNREACHABLE_WHILE_MOVING
    assert door.is_moving is True
    assert outcome.status.position is DoorPosition.CLOSING


async def test_a_stopped_door_reverses_on_the_next_press(clock):
    # A door that can actually be stopped, which means hardware that
    # pulses. Through an MSG100 the bridge never reaches STOPPED at all
    # - it cannot interrupt a travelling door, and it cannot see the
    # wall button that can. The state machine under test is the same
    # for both; only the reachability differs.
    door = SimulatedDoorDevice(clock=clock, travel_seconds=TRAVEL, pulses=True)
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(5)
    await controller.refresh()
    await controller.press()  # stop partway while opening

    # The gap lets the simulated opener's own debounce clear, so this
    # test exercises the reversal rather than a swallowed pulse. It is
    # NOT the controller holding anything back any more: a dry contact
    # declares no swallowing window, so nothing here is spaced. See
    # DoorDevice.pulse_spacing_seconds.
    clock.advance(BETWEEN_PRESSES)
    outcome = await controller.press()

    assert outcome.result is PressResult.PRESSED
    assert outcome.status.position is DoorPosition.CLOSING
    assert door.is_moving is True


async def test_a_full_cycle_lands_back_on_closed(door, clock):
    controller = build(door, clock)
    await controller.refresh()

    await controller.press()
    clock.advance(TRAVEL + 1)
    assert (await controller.refresh()).position is DoorPosition.OPEN

    await controller.press()
    clock.advance(TRAVEL + 1)
    status = await controller.refresh()

    assert status.position is DoorPosition.CLOSED
    assert status.sensor_closed is True
    assert status.next_action is NextAction.OPEN


# -- a wall button never argues -------------------------------------------


async def test_a_door_at_rest_is_never_refused_while_online(door, clock):
    """It was "never refused" flat, on the reasoning that a wall button
    never argues. The hardware made a liar of that for one state only -
    a door already travelling, which an MSG100 cannot reach - so the
    door is let arrive between presses and the rule stands for the
    rest."""
    controller = build(door, clock)
    await controller.refresh()

    for _ in range(6):
        outcome = await controller.press()
        assert outcome.result is PressResult.PRESSED
        assert outcome.http_status == 202
        clock.advance(TRAVEL + 1)
        await controller.refresh()


async def test_pressing_an_already_open_door_still_pulses(door, clock):
    """The old design called this a no-op. A real button has no such idea."""
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    await controller.press()
    clock.advance(1)

    assert door.is_moving is True, "press on an open door must start it closing"


# -- the MSG100 intent trick ----------------------------------------------


class RecordingDevice(DoorDevice):
    """Records the intents it is given, so the pulse trick can be asserted."""

    def __init__(self, fully_closed: bool) -> None:
        self.fully_closed = fully_closed
        self.intents: list[DoorPosition] = []

    async def read(self) -> SensorReading:
        return SensorReading(fully_closed=self.fully_closed)

    async def request(self, target: DoorPosition) -> None:
        self.intents.append(target)


async def test_a_shut_door_is_sent_one_command_and_a_not_shut_door_two(clock):
    """What actually goes on the wire, per state. See presses.py.

    A shut door takes "open" alone: against a shut switch that is the
    command that fires, and anything after it would pulse the opener a
    second time and stop the door it had just started.

    Anything NOT shut takes the pair. "Open" cannot move it - the switch
    already reads not-closed - but it becomes the last thing the module
    was told, which is what frees the "closed" behind it. Without that
    first command a door on its way down cannot be stopped at all: both
    values are already spent, one by the switch and one by the command
    that started it.
    """
    closed = RecordingDevice(fully_closed=True)
    await build(closed, clock).press()
    assert closed.intents == [DoorPosition.OPEN]

    not_closed = RecordingDevice(fully_closed=False)
    await build(not_closed, clock).press()
    assert not_closed.intents == [DoorPosition.CLOSED]


# -- honesty about what we cannot know ------------------------------------


async def test_a_door_found_open_is_reported_as_not_closed(clock):
    device = RecordingDevice(fully_closed=False)
    controller = build(device, clock)

    status = await controller.refresh()

    assert status.position is DoorPosition.NOT_CLOSED
    assert status.label == "Not closed"
    # Assumed to have finished opening, which is the common case.
    assert status.next_action is NextAction.CLOSE


async def test_a_door_opened_out_of_band_is_noticed(clock):
    device = RecordingDevice(fully_closed=True)
    controller = build(device, clock)
    assert (await controller.refresh()).position is DoorPosition.CLOSED

    device.fully_closed = False  # somebody used the remote
    status = await controller.refresh()

    assert status.position is DoorPosition.NOT_CLOSED


async def test_a_close_that_never_lands_is_reported_and_makes_no_promise(door, clock):
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    door.obstruct_next_close = True
    await controller.press()
    clock.advance(TRAVEL + GRACE + 1)
    status = await controller.refresh()

    assert status.close_failed is True
    assert status.label == "Close did not complete"
    # Stopped or reversed off an obstruction - nothing can tell them apart,
    # so the button refuses to predict.
    assert status.next_action is NextAction.UNKNOWN
    assert status.action_label == "Press"


async def test_reaching_closed_clears_a_previous_failure(door, clock):
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    door.obstruct_next_close = True
    await controller.press()
    clock.advance(TRAVEL + GRACE + 1)
    assert (await controller.refresh()).close_failed is True

    await controller.press()
    clock.advance(TRAVEL * 2)
    status = await controller.refresh()

    assert status.position is DoorPosition.CLOSED
    assert status.close_failed is False


async def test_pressing_after_a_failed_close_reports_moving_in_an_unpromised_direction(
    door, clock
):
    """F2 on the bridge: pulsing out of close_failed moves the door.

    Before MOVING existed, _apply_expected_effect moved close_failed to
    UNKNOWN (moving=False), so the client skipped both the travel wait
    and the settle read and sat on 'Position unknown' over a moving door.
    """
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    door.obstruct_next_close = True
    await controller.press()
    clock.advance(TRAVEL + GRACE + 1)
    assert (await controller.refresh()).close_failed is True

    outcome = await controller.press()
    assert outcome.result is PressResult.PRESSED
    assert outcome.status.close_failed is False
    assert outcome.status.position is DoorPosition.MOVING
    assert outcome.status.position.is_moving is True
    assert outcome.status.label == "Moving..."
    assert outcome.status.next_action is NextAction.UNKNOWN


async def test_an_unpromised_traverse_still_open_at_the_end_settles_to_not_closed(
    clock,
):
    """If F2 pulsed upward (because the previous close was stopped rather
    than reversed), the switch stays open and the door settles to
    NOT_CLOSED offering Close - not wedged on UNKNOWN.
    """
    device = RecordingDevice(fully_closed=False)
    controller = build(device, clock)
    await controller.refresh()               # NOT_CLOSED, UP
    await controller.press()                 # CLOSING
    clock.advance(TRAVEL + GRACE + 1)
    assert (await controller.refresh()).close_failed is True

    outcome = await controller.press()       # MOVING, direction NONE
    assert outcome.status.position is DoorPosition.MOVING

    clock.advance(5.0)
    assert (await controller.refresh()).position is DoorPosition.MOVING

    clock.advance(TRAVEL)
    settled = await controller.refresh()
    assert settled.position is DoorPosition.NOT_CLOSED
    assert settled.close_failed is False
    assert settled.next_action is NextAction.CLOSE


# -- the bridge losing the door -------------------------------------------


class DeadDevice(DoorDevice):
    async def read(self) -> SensorReading:
        raise DeviceUnreachable("no route to host")

    async def request(self, target: DoorPosition) -> None:
        raise DeviceUnreachable("no route to host")


async def test_an_unreachable_door_cannot_be_pressed(clock):
    controller = build(DeadDevice(), clock)
    for _ in range(3):
        await controller.refresh()

    status = controller.status
    assert status.online is False
    assert status.can_press is False
    assert status.label == "Can't reach the garage"

    outcome = await controller.press()
    assert outcome.result is PressResult.OFFLINE
    assert outcome.http_status == 503


async def test_direction_survives_a_stop_so_alternation_stays_right(clock):
    door = SimulatedDoorDevice(clock=clock, travel_seconds=TRAVEL, pulses=True)
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(5)
    await controller.refresh()
    status = (await controller.press()).status

    assert status.position is DoorPosition.STOPPED
    assert status.direction is Direction.UP


# -- a stop you asked for is not a fault ----------------------------------


async def test_a_deliberate_stop_is_not_an_error(clock):
    """Pressing mid-travel is a command, not a problem.

    The car colours the headline off close_failed, so this distinction is
    what separates a calm green "Stopped partway" from a red warning.

    Hardware that pulses, because that is the only kind where the press
    exists - see test_a_door_on_its_way_down_cannot_be_interrupted.
    """
    door = SimulatedDoorDevice(clock=clock, travel_seconds=TRAVEL, pulses=True)
    controller = build(door, clock)
    await controller.refresh()
    await controller.press()
    clock.advance(TRAVEL + 1)
    await controller.refresh()

    await controller.press()  # start closing
    clock.advance(5)
    await controller.refresh()
    status = (await controller.press()).status  # and stop it on purpose

    assert status.position is DoorPosition.STOPPED
    assert status.label == "Stopped partway"
    assert status.close_failed is False, "a deliberate stop is not a fault"


async def test_an_obstruction_and_a_deliberate_stop_are_told_apart(door, clock):
    """Same physical outcome - door halted, not closed - different meaning."""

    async def run(obstruct: bool):
        clock_ = FakeClock()
        device = SimulatedDoorDevice(clock=clock_, travel_seconds=TRAVEL)
        controller = build(device, clock_)
        await controller.refresh()
        await controller.press()
        clock_.advance(TRAVEL + 1)
        await controller.refresh()
        if obstruct:
            device.obstruct_next_close = True
            await controller.press()
            clock_.advance(TRAVEL + GRACE + 1)
            await controller.refresh()
        else:
            await controller.press()
            clock_.advance(5)
            await controller.refresh()
            await controller.press()
        return controller.status

    deliberate = await run(obstruct=False)
    obstructed = await run(obstruct=True)

    assert deliberate.close_failed is False
    assert obstructed.close_failed is True
    assert deliberate.label != obstructed.label


# -- the two durations are not interchangeable ----------------------------


async def test_the_open_time_decides_when_a_press_stops_versus_closes(clock):
    """Why open_seconds leans LOW, measured at 12.5 and set to 12.0.

    While we believe the door is opening, nothing is offered at all -
    an MSG100 cannot reach a moving door. Once we believe it is open, a
    press closes it. Getting that boundary wrong in the LATE direction
    means the control comes back to life before the door has arrived,
    and the press it then accepts is dropped in silence.
    """
    device = SimulatedDoorDevice(clock=clock, travel_seconds=12.5)
    controller = DoorController(
        device=device, clock=clock, open_seconds=12.0, close_seconds=11.0
    )
    await controller.refresh()
    await controller.press()

    clock.advance(11.9)
    assert (await controller.refresh()).can_press is False

    clock.advance(0.2)          # past our 12.0, before the door's real 12.5
    status = await controller.refresh()

    # We say open slightly early. A press now STOPS a still-moving door,
    # which is the harmless error. The reverse would close it.
    assert status.position is DoorPosition.OPEN
    assert status.next_action is NextAction.CLOSE


async def test_the_close_time_only_decides_when_a_close_is_overdue(clock):
    """The sensor, not the clock, reports an arrival.

    So close_seconds being imprecise costs nothing on a close that works -
    it only moves the moment we give up on one that does not.
    """
    device = SimulatedDoorDevice(clock=clock, travel_seconds=11.0)
    controller = DoorController(
        device=device, clock=clock, open_seconds=12.0, close_seconds=11.0
    )
    await controller.refresh()
    await controller.press()                 # opening
    clock.advance(13.0)
    await controller.refresh()               # open
    await controller.press()                 # closing

    clock.advance(11.2)
    status = await controller.refresh()

    assert status.position is DoorPosition.CLOSED
    assert status.close_failed is False


async def test_the_reported_duration_follows_the_direction_of_travel(clock):
    """Callers get one number, and it must be the applicable one."""
    device = SimulatedDoorDevice(clock=clock, travel_seconds=12.0)
    controller = DoorController(
        device=device, clock=clock, open_seconds=12.0, close_seconds=11.0
    )
    await controller.refresh()

    opening = await controller.press()
    assert opening.status.travel_seconds == 12.0

    clock.advance(13.0)
    await controller.refresh()
    closing = await controller.press()
    assert closing.status.travel_seconds == 11.0
