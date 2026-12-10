"""The shape every press has, and the one thing they all answer.

The family this belongs to, and why there is a class per door
state rather than one rule, is in garagebridge.presses.
"""

from __future__ import annotations

import abc
from ..device import DoorDevice
from ..doorstate import Direction, DoorPosition, NextAction


class DoorPress(abc.ABC):
    """What one press does to a door in one particular state."""

    #: What the opener will do with it, for the caller's button.
    action: NextAction
    #: What the door becomes once the press lands.
    becomes: DoorPosition
    #: Which way it is then travelling, or None to keep what it had.
    heading: Direction | None

    @property
    def acts(self) -> bool:
        """Whether pressing does anything at all.

        True for all but one of these. The exception is a door already
        travelling behind a device that cannot pulse - see
        WaitsForTheDoorToArrive - and it is the only honest answer
        there, because the alternative is a command the hardware drops
        in silence.
        """
        return True

    @abc.abstractmethod
    async def send(self, device: DoorDevice) -> None:
        """Put whatever it takes on the wire."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.action.value} -> {self.becomes.value})"
