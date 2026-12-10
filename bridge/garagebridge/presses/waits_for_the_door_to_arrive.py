"""The press that is not a press: a travelling door nothing can reach.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class WaitsForTheDoorToArrive(DoorPress):
    """A door already travelling, behind a device that cannot pulse.

    THE ONE PRESS THAT SENDS NOTHING, and the reason this is a class
    rather than a branch. There is no command that reaches a moving door
    through an MSG100 - see the module docstring - so the control is
    offered nothing until the door gets where it is going.

    What it replaces is worse than a dead button. The bridge used to
    send a command the module dropped in silence and then write
    "Stopped partway" over a door running to the floor. Twice.

    The door's own position and heading are kept, because that is what
    it is still doing.
    """

    action = NextAction.UNKNOWN

    @property
    def acts(self) -> bool:
        return False

    def __init__(self, becomes: DoorPosition, heading: Direction):
        self.becomes = becomes
        self.heading = heading

    async def send(self, device: DoorDevice) -> None:
        """Nothing. Deliberately, and the only `send` that is empty."""
