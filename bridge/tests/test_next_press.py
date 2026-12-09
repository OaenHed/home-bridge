"""What a press will do, decided in one place.

Four things follow from a press: what the door will do, what to believe
afterwards, what value goes on the wire, and whether anything at all can
be claimed about the result. They used to be worked out in four places -
two of them the same ladder of positions written out twice - and a week
went into one of them being wrong.

They are one object now, and a value with no clock and no network in it,
so the awkward cases cost a test rather than a walk to the garage.
"""

from __future__ import annotations

from garagebridge.doorstate import Direction, DoorPosition, NextAction, NextPress


def press(
    position: DoorPosition,
    direction: Direction = Direction.NONE,
    sensor_closed: bool | None = None,
    last_relay: DoorPosition | None = None,
) -> NextPress:
    if sensor_closed is None:
        sensor_closed = position is DoorPosition.CLOSED
    return NextPress.decide(
        position=position,
        direction=direction,
        sensor_closed=sensor_closed,
        last_relay=last_relay,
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
    it = press(DoorPosition.OPENING, Direction.UP, last_relay=DoorPosition.OPEN)

    assert it.action is NextAction.STOP
    assert it.becomes is DoorPosition.STOPPED
    assert it.heading is None, "None means keep what it had"


def test_a_door_stopped_on_the_way_up_closes_next():
    it = press(DoorPosition.STOPPED, Direction.UP, sensor_closed=False)

    assert it.action is NextAction.CLOSE


def test_a_door_stopped_on_the_way_down_opens_next():
    it = press(DoorPosition.STOPPED, Direction.DOWN, sensor_closed=False)

    assert it.action is NextAction.OPEN


def test_a_door_with_no_known_direction_promises_nothing():
    """After a close that never completed, say. The pulse starts the
    motor; which way it goes is not ours to promise."""
    it = press(DoorPosition.NOT_CLOSED, Direction.NONE, sensor_closed=False)

    assert it.action is NextAction.UNKNOWN
    assert it.becomes is DoorPosition.MOVING


# ------------------------------------------------------- what goes on the wire
#
# The module has no "press the button". It takes a state and throws the
# relay when that state differs from what it believes - and it believes
# two different things depending on whether it is mid-job. The door's
# own position says which, with no stopwatch anywhere.


def test_a_door_at_rest_is_contradicted_through_its_SENSOR():
    """Settled, so the module is back on its reed switch."""
    assert press(DoorPosition.CLOSED, sensor_closed=True).relay is DoorPosition.OPEN
    assert press(DoorPosition.OPEN, sensor_closed=False).relay is DoorPosition.CLOSED


def test_a_MOVING_door_is_contradicted_through_THE_LAST_COMMAND():
    """THE ONE THAT COST A DOOR.

    A closing door reads not-closed, so the sensor rule sends "closed" -
    which is exactly what the module is already holding, so the relay
    never fires and the door cannot be stopped. It ran to the floor
    while the screen said "Stopped partway".

    It is moving BECAUSE of a command we sent seconds ago, so the module
    is certainly still acting on that. The opposite of it is what
    disagrees.
    """
    stopping_a_fall = press(
        DoorPosition.CLOSING, Direction.DOWN,
        sensor_closed=False, last_relay=DoorPosition.CLOSED,
    )

    assert stopping_a_fall.relay is DoorPosition.OPEN


def test_stopping_a_rising_door_still_sends_what_it_always_did():
    """The case that always worked, unchanged. Both rules agree here,
    which is why nobody noticed the other one was wrong."""
    it = press(
        DoorPosition.OPENING, Direction.UP,
        sensor_closed=False, last_relay=DoorPosition.OPEN,
    )

    assert it.relay is DoorPosition.CLOSED


def test_a_moving_door_we_did_not_start_falls_back_to_the_sensor():
    """Somebody used the remote. There is no last command to contradict,
    so the only thing left to disagree with is the switch."""
    it = press(DoorPosition.MOVING, Direction.NONE, sensor_closed=False)

    assert it.relay is DoorPosition.CLOSED


def test_the_action_and_the_wire_value_answer_different_questions():
    # Pinned so nobody "fixes" the contradiction. The action is what the
    # OPENER will do; the relay value is just what makes the contact close.
    it = press(DoorPosition.STOPPED, Direction.DOWN, sensor_closed=False)

    assert it.action is NextAction.OPEN
    assert it.relay is DoorPosition.CLOSED


# ---------------------------------------------- which way to be wrong
#
# A press at rest may repeat the last command and do nothing, and
# nothing here can see which. It is believed anyway, deliberately:
# believing a press that did nothing leaves a wrong label on a door
# standing still, and the next read corrects it. DISbelieving one that
# landed leaves "Stopped partway" over a door that is moving, which is
# the error that puts somebody underneath it.


def test_a_press_that_may_do_nothing_is_still_believed():
    """The reverse after a stop. Both rules point at the same payload,
    and there is no third value to try."""
    it = press(
        DoorPosition.STOPPED, Direction.UP,
        sensor_closed=False, last_relay=DoorPosition.CLOSED,
    )

    assert it.relay is DoorPosition.CLOSED, "no other value is available"
    assert it.becomes is DoorPosition.CLOSING


def test_the_stop_of_a_moving_door_is_never_a_repeat():
    """The claim that can hurt somebody, and why it is now sound.

    "A moving door has halted" is the one belief whose error leaves a
    person standing under a door the screen says is still. It is safe
    because the press behind it always fires: it contradicts the last
    command by construction, whichever way the door was going.
    """
    for heading, sent in (
        (Direction.UP, DoorPosition.OPEN),
        (Direction.DOWN, DoorPosition.CLOSED),
    ):
        position = (
            DoorPosition.OPENING if heading is Direction.UP else DoorPosition.CLOSING
        )
        it = press(position, heading, sensor_closed=False, last_relay=sent)

        assert it.relay is not sent, f"a {position.value} door must still be stoppable"
        assert it.becomes is DoorPosition.STOPPED
