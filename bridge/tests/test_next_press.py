"""What a press will do, decided in one place.

Four things follow from a press: what the door will do, what to believe
afterwards, what value goes on the wire, and whether that value can
achieve anything. They used to be worked out in four places - two of
them the same ladder of positions written out twice - and a week went
into one of them being wrong.

They are one object now, and a value with no clock and no network in it,
so the awkward cases cost a test rather than a walk to the garage.
"""

from __future__ import annotations

import pytest

from garagebridge.doorstate import Direction, DoorPosition, NextAction, NextPress


def press(
    position: DoorPosition,
    direction: Direction = Direction.NONE,
    sensor_closed: bool | None = None,
    last_relay: DoorPosition | None = None,
    since: float | None = None,
    window: float = 5.0,
) -> NextPress:
    if sensor_closed is None:
        sensor_closed = position is DoorPosition.CLOSED
    return NextPress.decide(
        position=position,
        direction=direction,
        sensor_closed=sensor_closed,
        last_relay=last_relay,
        since_last_relay=since,
        module_window_seconds=window,
    )


# --------------------------------------------------------- what the door does


def test_a_shut_door_opens():
    it = press(DoorPosition.CLOSED)

    assert it.action is NextAction.OPEN
    assert it.becomes is DoorPosition.OPENING
    assert it.heading is Direction.UP


def test_a_moving_door_stops_and_keeps_its_direction():
    """The stop keeps the direction deliberately: the press after it
    alternates off whichever way it had been travelling."""
    it = press(DoorPosition.OPENING, Direction.UP)

    assert it.action is NextAction.STOP
    assert it.becomes is DoorPosition.STOPPED
    assert it.heading is None, "None means keep what it had"


def test_a_door_stopped_on_the_way_up_closes_next():
    it = press(DoorPosition.STOPPED, Direction.UP, sensor_closed=False)

    assert it.action is NextAction.CLOSE
    assert it.becomes is DoorPosition.CLOSING


def test_a_door_stopped_on_the_way_down_opens_next():
    it = press(DoorPosition.STOPPED, Direction.DOWN, sensor_closed=False)

    assert it.action is NextAction.OPEN
    assert it.becomes is DoorPosition.OPENING


def test_a_door_with_no_known_direction_promises_nothing():
    """After a close that never completed, say. The pulse starts the
    motor; which way it goes is not ours to promise."""
    it = press(DoorPosition.NOT_CLOSED, Direction.NONE, sensor_closed=False)

    assert it.action is NextAction.UNKNOWN
    assert it.becomes is DoorPosition.MOVING


# ------------------------------------------------------- what goes on the wire


def test_the_wire_value_always_contradicts_the_sensor():
    """Not a request about the door. The module fires its relay when the
    state it is given differs from what it believes, and the reed switch
    is what it believes - so this is simply the thing that makes the
    contact close."""
    assert press(DoorPosition.CLOSED, sensor_closed=True).relay is DoorPosition.OPEN
    assert press(DoorPosition.OPEN, sensor_closed=False).relay is DoorPosition.CLOSED


def test_closing_a_door_sends_closed_even_though_it_is_called_open_elsewhere():
    # The action and the wire value answer different questions and are
    # allowed to look contradictory. Pinned so nobody "fixes" it.
    it = press(DoorPosition.STOPPED, Direction.DOWN, sensor_closed=False)

    assert it.action is NextAction.OPEN
    assert it.relay is DoorPosition.CLOSED


# ------------------------------------------------------------ whether it lands


def test_an_ordinary_press_lands():
    assert press(DoorPosition.CLOSED).lands


def test_stopping_a_RISING_door_lands():
    """The last command was "open"; the stop sends "closed". Different,
    so the relay fires."""
    it = press(
        DoorPosition.OPENING, Direction.UP,
        sensor_closed=False, last_relay=DoorPosition.OPEN, since=1.0,
    )

    assert it.lands
    assert it.withheld_seconds == 0.0


def test_stopping_a_FALLING_door_does_NOT_land():
    """The case that matters most, and the one nothing can fix here.

    The last command was already "closed", and so is the stop - the
    sensor still reads not-closed, so there is no other value to send.
    The module drops the repeat and the door keeps coming down.

    It is the module, not the opener: from the wall button the same
    press stops it at once. A dry contact would not have the problem.
    """
    it = press(
        DoorPosition.CLOSING, Direction.DOWN,
        sensor_closed=False, last_relay=DoorPosition.CLOSED, since=1.0, window=5.0,
    )

    assert not it.lands
    assert it.withheld_seconds == pytest.approx(4.0)


def test_reversing_after_a_stop_does_not_land_either():
    """Two presses, both "closed": the one that stopped the rising door
    and the one that would send it down."""
    it = press(
        DoorPosition.STOPPED, Direction.UP,
        sensor_closed=False, last_relay=DoorPosition.CLOSED, since=2.0, window=5.0,
    )

    assert not it.lands
    assert it.withheld_seconds == pytest.approx(3.0)


def test_once_the_window_passes_the_same_press_lands():
    it = press(
        DoorPosition.STOPPED, Direction.UP,
        sensor_closed=False, last_relay=DoorPosition.CLOSED, since=5.5, window=5.0,
    )

    assert it.lands


def test_nothing_sent_yet_means_nothing_withheld():
    """A bridge that has just started has told the module nothing, so it
    has no reason to believe a press would be dropped."""
    assert press(DoorPosition.NOT_CLOSED, sensor_closed=False, last_relay=None).lands
