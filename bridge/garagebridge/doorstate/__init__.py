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

from .direction import Direction
from .door_position import DoorPosition
from .door_status import DoorStatus
from .interruption import Interruption
from .next_action import NextAction


__all__ = [
    "Direction",
    "DoorPosition",
    "DoorStatus",
    "Interruption",
    "NextAction",
]
