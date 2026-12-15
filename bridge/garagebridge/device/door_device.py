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

    @property
    def pulse_spacing_seconds(self) -> float:
        """How long after a request this device will eat the next one.

        Zero, and that is the honest default: a dry contact across the
        opener's button terminals has no such window. It closes whenever
        it is told to, and the Chamberlain logic board on the other side
        of it acts on every closure - which is why the wall button can
        stop a door and reverse it in the same second.

        It is asked of the DEVICE for the same reason [pulses] is, and
        the reason is not symmetry. This number spent its life as one
        constant on DoorController, applied to every door the bridge
        drives, and the incident that justified it - a door pressed
        again a second after being stopped, the trigger swallowed, the
        bridge then describing thirteen seconds of travel that never
        happened - was LATER ATTRIBUTED TO THE MSG100 dropping a
        repeated command rather than to the opener. So the controller
        was enforcing one module's defect against hardware that does not
        have it, and the owner met it as a garage door that refused to
        reverse.

        A press inside the window is refused and says so. That is worth
        having where the window is real: a pulse the bridge believes
        landed is worse than one it never sent. It is worth nothing
        where the window is imaginary, and there it is indistinguishable
        from a bug.

        **Information about the hardware, not a policy about doors.** A
        device that knows it swallows repeats says how long for; nobody
        asks its owner, and no number here is typed into a form. See
        MerossLanDoorDevice, which is the one implementation that
        returns anything but zero.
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
