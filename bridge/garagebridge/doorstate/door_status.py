"""Everything a caller is told about a door, in one value.

Its family, and why it is shaped this way, is in garagebridge.doorstate.
"""

from __future__ import annotations

from dataclasses import dataclass
from .direction import Direction
from .door_position import DoorPosition
from .next_action import NextAction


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
