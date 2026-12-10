"""A press the bridge understood and deliberately did not perform.

Its family, and why it is shaped this way, is in garagebridge.doorstate.
"""

from __future__ import annotations

from dataclasses import dataclass
from .next_action import NextAction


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
