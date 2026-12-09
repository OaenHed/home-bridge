"""The single source of truth for what the garage door is doing.

This models a wall button, because that is literally what the hardware is.
The MSG100 bridges the opener's wall-button terminals, so the only act
available to anyone - us, the remote, a person in the garage - is one pulse.
The opener decides what that pulse means:

    closed      -> opens
    opening     -> stops partway
    stopped     -> moves the other way from last time
    open        -> closes
    closing     -> stops partway

Everything the car shows is derived from one DoorStatus value, built
complete and never mutated, so the label and the button cannot disagree.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


class DoorPosition(enum.Enum):
    """Where we believe the door is.

    Only CLOSED is ever directly sensed. The reed switch reports exactly one
    bit - fully closed, or not - so OPEN, OPENING, CLOSING and STOPPED are
    all inference layered on top of "not closed".
    """

    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    CLOSING = "closing"
    MOVING = "moving"
    STOPPED = "stopped"
    NOT_CLOSED = "not_closed"
    UNKNOWN = "unknown"

    @property
    def is_moving(self) -> bool:
        return self in (
            DoorPosition.OPENING,
            DoorPosition.CLOSING,
            DoorPosition.MOVING,
        )


class Direction(enum.Enum):
    """Which way the opener last travelled. It alternates on every pulse."""

    UP = "up"
    DOWN = "down"
    NONE = "none"


class NextAction(enum.Enum):
    """What the next press is expected to do.

    UNKNOWN is not a failure - it is the honest answer when we have lost
    track, for instance after a restart or after somebody used the remote.
    The press still works; we just will not promise what it does.
    """

    OPEN = "open"
    STOP = "stop"
    CLOSE = "close"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class NextPress:
    """What the next press will do, decided once.

    THE WHOLE POINT. Four things follow from one press and they used to
    be worked out in four places: what the door will do (for the button's
    label), what to believe afterwards (dead reckoning), what value goes
    on the wire, and whether that value can achieve anything at all.
    Two of them - the label and the belief - were the SAME ladder of
    positions written out twice, free to drift, and the other two were
    one-line expressions copied where needed.

    Nothing about a press is decided anywhere else now. Given where the
    door is and what the module was last told, this says everything that
    follows, and the controller carries it out.

    It is a value, built from facts and holding no clock, so the whole
    decision can be examined in a test without a door, a bridge or a
    network - which is what makes the awkward cases cheap to pin down.
    """

    #: What the opener will do with it - for the caller's button.
    action: NextAction
    #: What the door becomes, assuming the relay fires.
    becomes: DoorPosition
    #: Which way it is then travelling, or None to keep what it had.
    heading: Direction | None
    #: The value that makes the relay fire. See `decide`.
    relay: DoorPosition

    @classmethod
    def decide(
        cls,
        *,
        position: DoorPosition,
        direction: Direction,
        sensor_closed: bool,
        last_relay: DoorPosition | None = None,
    ) -> "NextPress":
        """Work out everything that follows from pressing, once.

        THE RELAY VALUE IS NOT A REQUEST ABOUT THE DOOR. The module has
        no "press the button"; it takes a state, and it throws the relay
        when that state differs from what it currently believes. Which
        way the door then travels is the opener's own decision, from its
        single button, exactly as it is from the wall. So the only
        question here is: what value disagrees with what the module
        believes right now?

        IT BELIEVES TWO DIFFERENT THINGS, and the door says which.

        A MOVING DOOR is moving because of a command we sent seconds
        ago, so the module is certainly still acting on it. What
        disagrees is the opposite of THAT - of the last thing we sent.
        Sending the opposite of the sensor instead is what made a stop
        impossible: a closing door reads not-closed, so the stop went
        out as "closed", which is precisely what the module was already
        holding. The relay never fired. The door ran to the floor while
        the screen said "Stopped partway".

        A DOOR AT REST has let the module settle back onto its reed
        switch, and the opposite of the SENSOR is what disagrees. That
        is the rule that has always worked for opening a shut door and
        closing an open one, and it has to stay: once the module is back
        on the switch, "the opposite of what I last sent" can be exactly
        what it already believes, and fires nothing.

        NO TIMER, and that is deliberate. An earlier version of this
        chose between the two rules with a stopwatch - how long since we
        last spoke, against a window - and the window was a guess twice
        over. The second guess came from the module itself, its reported
        door duration, and the real door disproved it: five seconds had
        passed and the repeat was still dropped. The door's own position
        answers the same question without a number in it, because a door
        that is moving is a door the module has not finished with.

        WHAT THIS STILL CANNOT FIX, said plainly. A door at REST whose
        last command already contradicted the sensor - the reverse after
        a stop - has no value left that is known to disagree with
        anything. Both rules point at the same payload. It is sent, and
        it does nothing until the module loses interest in the first.
        Nothing here can see that happen.

        It is still BELIEVED, and that is a deliberate choice about
        which way to be wrong. Believing a press that did nothing leaves
        a wrong label on a door standing still, and the next read
        corrects it. DISbelieving a press that did land leaves "Stopped
        partway" on screen over a door that is moving - and that is the
        error that puts somebody underneath it. Only the first is
        survivable, so that is the one this errs towards.

        The dangerous claim - that a MOVING door has halted - is sound
        by construction now. A stop contradicts the last command, so the
        relay fires.
        """
        action, becomes, heading = cls._outcome(position, direction)

        if position.is_moving and last_relay is not None:
            relay = (
                DoorPosition.CLOSED
                if last_relay is DoorPosition.OPEN
                else DoorPosition.OPEN
            )
        else:
            relay = DoorPosition.OPEN if sensor_closed else DoorPosition.CLOSED

        return cls(
            action=action, becomes=becomes, heading=heading, relay=relay
        )

    @staticmethod
    def _outcome(
        position: DoorPosition, direction: Direction
    ) -> tuple[NextAction, DoorPosition, Direction | None]:
        """The opener's own behaviour: one ladder, walked once.

        It alternates. From rest it travels opposite to last time; while
        moving it stops. Where we genuinely do not know which way it went
        last, we say so rather than promise - UNKNOWN is not a failure,
        it is the honest answer after a restart or after somebody used
        the remote.

        A stop keeps the direction it was travelling (heading None), and
        that is deliberate: the press after it alternates off that
        direction.
        """
        if position is DoorPosition.CLOSED:
            return NextAction.OPEN, DoorPosition.OPENING, Direction.UP

        if position.is_moving:
            return NextAction.STOP, DoorPosition.STOPPED, None

        if position is DoorPosition.OPEN:
            return NextAction.CLOSE, DoorPosition.CLOSING, Direction.DOWN

        if position in (DoorPosition.STOPPED, DoorPosition.NOT_CLOSED):
            if direction is Direction.UP:
                return NextAction.CLOSE, DoorPosition.CLOSING, Direction.DOWN
            if direction is Direction.DOWN:
                return NextAction.OPEN, DoorPosition.OPENING, Direction.UP
            # Stationary with no known last direction - after a close
            # that did not complete, say. The pulse starts the motor; we
            # just cannot promise which way it goes.
            return NextAction.UNKNOWN, DoorPosition.MOVING, Direction.NONE

        # No idea where it was. The sensor may rescue us.
        return NextAction.UNKNOWN, DoorPosition.UNKNOWN, Direction.NONE


@dataclass(frozen=True)
class Interruption:
    """A declared intent that the door disagreed with.

    The safety case: the screen can be stale. A phone that last heard
    "closed" will offer "Open", and if the door has since been opened by the
    remote, honouring that press would CLOSE a door the driver believes is
    shut - possibly onto something. So a press now declares what it believes
    it is doing, and when the belief is wrong the pulse is withheld and this
    is returned instead.

    It is a confirmation, not a refusal. Pressing again goes through: the
    door reports what it really is, the driver reads it, and the second
    press is an informed one. That is the only departure from the wall
    button, and it is deliberate - a wall button is pressed by somebody
    standing in front of the door, who can see it.

    `recovery_action` is what the next press will ACTUALLY do, not a
    preference. A label promising "close" over a door that is about to stop
    partway would be worse than no label at all.
    """

    message: str
    recovery_action: "NextAction"
    sensor_closed: bool
    # How long the offer stands. Sent to the caller so the screen can show
    # it for exactly that long: two numbers describing one interaction is
    # how somebody ends up pressing into a window that closed while the
    # message telling them about it had already gone.
    confirm_seconds: float = 120.0

    @property
    def recovery_label(self) -> str:
        """The toast at the end of the hold."""
        return f"Push again to {self._recovery_word}"

    @property
    def _recovery_word(self) -> str:
        if self.recovery_action is not NextAction.UNKNOWN:
            return {
                NextAction.OPEN: "open",
                NextAction.STOP: "stop",
                NextAction.CLOSE: "close",
            }[self.recovery_action]
        # Nothing is known about which way it last went, so fall back to
        # what the pulse will actually ask the MSG100 for - which is the
        # same thing: close anything that is not shut.
        return "open" if self.sensor_closed else "close"

    def as_json(self) -> dict:
        return {
            "message": self.message,
            "recoveryAction": self.recovery_action.value,
            "recoveryLabel": self.recovery_label,
            "confirmSeconds": round(self.confirm_seconds, 1),
        }


@dataclass(frozen=True)
class DoorStatus:
    """A complete, self-consistent answer about the door.

    Built in exactly one place (DoorController) and handed out whole. The
    display label and the action label live here rather than in the car, so
    that the button text and the state text can never contradict each other.
    """

    position: DoorPosition
    next_action: NextAction
    direction: Direction
    online: bool
    sensor_closed: bool
    seconds_in_position: float
    close_failed: bool = False
    # How long a full open or close takes. Sent to callers because without
    # it an app that does not poll has no idea when the door has finished
    # travelling - it would sit on "Opening..." forever and then disagree
    # with the bridge about every press after that.
    # How long the movement CURRENTLY under way takes - the open time
    # while opening, the close time while closing. One number because a
    # caller only ever needs the one that applies now.
    travel_seconds: float = 12.0

    @property
    def can_press(self) -> bool:
        """A wall button is always live. Only an unreachable bridge stops it."""
        return self.online

    @property
    def label(self) -> str:
        if not self.online:
            return "Can't reach the garage"
        if self.close_failed:
            # Worth saying out loud: the door was asked to shut and did not.
            return "Close did not complete"
        return {
            DoorPosition.CLOSED: "Closed",
            DoorPosition.OPENING: "Opening...",
            DoorPosition.OPEN: "Open",
            DoorPosition.CLOSING: "Closing...",
            DoorPosition.MOVING: "Moving...",
            DoorPosition.STOPPED: "Stopped partway",
            DoorPosition.NOT_CLOSED: "Not closed",
            DoorPosition.UNKNOWN: "Position unknown",
        }[self.position]

    @property
    def action_label(self) -> str:
        """What the button should say - i.e. what a press will do."""
        if not self.online:
            return "Press"
        return {
            NextAction.OPEN: "Open",
            NextAction.STOP: "Stop",
            NextAction.CLOSE: "Close",
            NextAction.UNKNOWN: "Press",
        }[self.next_action]

    def as_json(self) -> dict:
        return {
            "position": self.position.value,
            "moving": self.position.is_moving,
            "nextAction": self.next_action.value,
            "direction": self.direction.value,
            "online": self.online,
            "sensorClosed": self.sensor_closed,
            "label": self.label,
            "actionLabel": self.action_label,
            "canPress": self.can_press,
            "closeFailed": self.close_failed,
            "secondsInPosition": round(self.seconds_in_position, 1),
            "travelSeconds": round(self.travel_seconds, 1),
        }
