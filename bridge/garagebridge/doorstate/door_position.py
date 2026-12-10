"""Where the door is, as far as anybody can tell.

Its family, and why it is shaped this way, is in garagebridge.doorstate.
"""

from __future__ import annotations

import enum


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
