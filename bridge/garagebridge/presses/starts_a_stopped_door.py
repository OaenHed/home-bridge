"""The press that sends a door standing part way on its way again.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class StartsAStoppedDoor(DoorPress):
    """A door standing part way, sent whichever way it was not going.

    Which way that is depends on how it got there, so the three facts
    are constructor arguments - the opener's own alternating behaviour,
    and the whole of the difference between the two cases.
    """

    def __init__(self, action: NextAction, becomes: DoorPosition, heading: Direction):
        self.action = action
        self.becomes = becomes
        self.heading = heading

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)
