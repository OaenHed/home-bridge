"""The press that lifts a shut door off the floor.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class OpensAShutDoor(DoorPress):
    action = NextAction.OPEN
    becomes = DoorPosition.OPENING
    heading = Direction.UP

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.OPEN)
