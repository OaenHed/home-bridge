"""The press for a door whose position is unknown.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class PressesADoorNobodyCanPlace(DoorPress):
    """Position unknown, so the SWITCH alone decides what to send.

    It is the one fact available after a restart, and it is enough:
    whichever value contradicts the switch is the one that fires.
    Nothing is claimed about the result - the sensor read afterwards
    will say more than a guess here could.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.UNKNOWN
    heading = Direction.NONE

    def __init__(self, sensor_closed: bool):
        self._sensor_closed = sensor_closed

    async def send(self, device: DoorDevice) -> None:
        await device.request(
            DoorPosition.OPEN if self._sensor_closed else DoorPosition.CLOSED
        )
