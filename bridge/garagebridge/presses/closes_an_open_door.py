"""The press that brings a standing-open door down.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class ClosesAnOpenDoor(DoorPress):
    action = NextAction.CLOSE
    becomes = DoorPosition.CLOSING
    heading = Direction.DOWN

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)
