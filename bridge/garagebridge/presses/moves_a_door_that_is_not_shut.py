"""The press for a door that is somewhere, and nobody knows which way it last went.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

from .door_press import DoorPress
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class MovesADoorThatIsNotShut(DoorPress):
    """Somewhere not-closed, with no idea which way it last went.

    After a close that did not complete, or a restart. The press starts
    the motor; which way it goes is the opener's business and is not
    promised here.
    """

    action = NextAction.UNKNOWN
    becomes = DoorPosition.MOVING
    heading = Direction.NONE

    async def send(self, device: DoorDevice) -> None:
        await device.request(DoorPosition.CLOSED)
