"""What the bridge needs from a piece of garage hardware, and nothing more.

The MSG100 can do exactly two things: report whether its contact sensor sees
the door fully closed, and ask the opener to move. Everything else - travel
timing, obstruction detection, idempotency - is inference that belongs to
DoorController, not to the device.
"""

from __future__ import annotations

import abc
import time
from dataclasses import dataclass

from .doorstate import DoorPosition


class DeviceUnreachable(Exception):
    """The device did not answer. Distinct from 'the door is in a bad state'."""


@dataclass(frozen=True)
class SensorReading:
    """One observation from the door's contact sensor.

    `fully_closed` is the only thing the hardware actually knows. A sensor
    that is not fully_closed means open OR mid-travel - it cannot tell them
    apart, which is why opening has to be timed rather than sensed.
    """

    fully_closed: bool


class DoorDevice(abc.ABC):
    """A thing that can observe and nudge a garage door."""

    @abc.abstractmethod
    async def read(self) -> SensorReading:
        """Raise DeviceUnreachable if the hardware does not answer."""

    @abc.abstractmethod
    async def request(self, target: DoorPosition) -> None:
        """State an intent. `target` is CLOSED or OPEN only.

        This is NOT "pulse the relay". The MSG100 fires the relay only when
        the intent disagrees with its own reed switch - asking it to open a
        door the switch calls not-closed does nothing at all. Callers that
        want a guaranteed pulse must pick the intent that contradicts the
        sensor; see DoorController.press.
        """


class Clock(abc.ABC):
    """Injected so the controller's timing can be tested without sleeping."""

    @abc.abstractmethod
    def monotonic(self) -> float:
        pass


class SystemClock(Clock):
    def monotonic(self) -> float:
        return time.monotonic()
