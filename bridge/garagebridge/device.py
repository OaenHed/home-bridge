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
from .iot import ProbeResult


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

    @property
    def repeat_window_seconds(self) -> float:
        """How long this device ignores a repeat of what it was last told.

        A fact about the HARDWARE, which is why it is asked of the
        hardware. The MSG100 takes a state rather than a pulse and fires
        its relay only when that state changes, and it goes on treating
        the last state it was given as current for the length of its own
        door timer - so a second command saying the same thing inside
        that window is dropped. Not refused, not sent in error: ignored,
        invisibly, because the only feedback is a reed switch reporting
        shut or not-shut much later.

        Zero is the right answer for anything without that problem, and
        for anything that has not been able to find out. A dry contact
        has no such window at all; a module that has not been asked yet,
        or that declined to say, has none that anybody knows about.

        Zero means WITHHOLD NOTHING - the press goes out and may be
        dropped, which is what happened before any of this was modelled.
        It is deliberately not a stand-in figure. A plausible guess here
        is worse than no answer, because it is acted on all the way to
        the screen: the factory setting lived in this position for a day
        and greyed an owner's button for fifteen seconds after every
        stop, over a module they had set to five.
        """
        return 0.0

    async def probe(self) -> ProbeResult:
        """Whether this piece of hardware is there, asked now.

        Concrete, and written in terms of `read` because every door
        device has one: if the sensor answers, the thing is on the
        network, signed for correctly and talking. An implementation
        with a better question - one that can also check the channel it
        was given actually exists - overrides this.

        Never raises. Unreachable is the answer.
        """
        try:
            await self.read()
        except DeviceUnreachable as error:
            return ProbeResult(False, str(error))
        return ProbeResult(True, "answered")

    async def aclose(self) -> None:
        """Release whatever this was holding open. Nothing, by default.

        Concrete rather than abstract so that having nothing to release is
        an ordinary answer a device gives for itself - the simulator holds
        no socket and inherits this unchanged. The alternative was the
        owner probing for a closer with getattr before daring to call one,
        which is a type check in disguise and goes wrong silently the day
        somebody renames the method.
        """


class Clock(abc.ABC):
    """Injected so the controller's timing can be tested without sleeping."""

    @abc.abstractmethod
    def monotonic(self) -> float:
        pass


class SystemClock(Clock):
    def monotonic(self) -> float:
        return time.monotonic()
