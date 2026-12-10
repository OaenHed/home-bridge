"""The press that halts a door part way. Only on hardware that pulses.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import DoorPosition, NextAction


class StopsAMovingDoor(DoorPress):
    """For hardware that can actually pulse. Not the MSG100.

    A dry contact across the opener's button terminals, or a myQ, stops
    a door going either way - which is simply what the wall button does.
    The direction is KEPT deliberately: the press after a stop
    alternates off whichever way it had been travelling.
    """

    action = NextAction.STOP
    becomes = DoorPosition.STOPPED
    heading = None

    def __init__(self, sensor_closed: bool):
        self._sensor_closed = sensor_closed

    async def send(self, device: DoorDevice) -> None:
        await device.request(
            DoorPosition.OPEN if self._sensor_closed else DoorPosition.CLOSED
        )
