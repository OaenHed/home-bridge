"""What the bridge needs from a piece of garage hardware.

Its family, and why it is shaped this way, is in garagebridge.device.
"""

from __future__ import annotations

import abc
from .device_unreachable import DeviceUnreachable
from .sensor_reading import SensorReading
from ..doorstate import DoorPosition
from ..iot import ProbeResult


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
    def pulses(self) -> bool:
        """Whether a request reaches the opener as a BUTTON PRESS.

        True for a dry contact across the opener's button terminals, and
        for anything that behaves like one. The contact closes for a
        moment whenever it is told to, so a door is stopped part way by
        the same press that would have started it - which is exactly
        what the button on the garage wall does.

        False for a device that commands POSITIONS. The MSG100 is given
        "the door should be open" or "should be closed" and throws its
        relay only when that is new to it, which a door already in
        motion makes impossible: the switch kills one value and the
        command that started it moving kills the other. See
        garagebridge.presses.

        It decides exactly one thing - whether a travelling door can be
        interrupted - and it is asked of the device because that is
        whose limitation it is. A door is a door; this one is wired to a
        module that cannot do it.
        """
        return True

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
