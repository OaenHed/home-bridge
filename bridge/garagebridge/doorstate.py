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
    # Whether a press right now would reach the opener at all.
    #
    # False in one situation: a door already travelling behind a device
    # that commands positions rather than pulsing. See can_press and
    # garagebridge.presses.WaitsForTheDoorToArrive.
    offers_a_press: bool = True

    @property
    def can_press(self) -> bool:
        """Whether pressing would do anything.

        A wall button is always live, and this was `online` alone for a
        long time on exactly that reasoning. The hardware made a liar of
        it: an MSG100 cannot reach a door that is already travelling, so
        a tile offering "Stop" over a closing door was a button that did
        nothing while the screen reported that it had.

        `offers_a_press` is the door's own answer to that, and it is
        false in one state on one kind of device. Everything else is
        unchanged.
        """
        return self.online and self.offers_a_press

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
