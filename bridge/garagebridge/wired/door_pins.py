"""The three wires a garage door actually needs.

Two to read and one to pulse. That is the whole of what a door wired
straight to the bridge asks of its hardware, and it is deliberately
smaller than DoorDevice - no intents, no positions, no protocol. A
contact either is made or it is not, and a relay either closes for a
moment or it does not.

READS ARE SYNCHRONOUS, and that is not an oversight. Reading a GPIO pin
is a register read; pretending it might take time would put an `await`
in front of something that cannot block and invite a caller to imagine
it is expensive. The pulse IS awaitable, because it genuinely holds the
contact closed for a few hundred milliseconds.

If a door ever arrives over a network - a Pico in the garage, say - that
is a different implementation with a different shape, and the interface
changes then rather than being bent now for a device nobody owns.

Its family, and why it is shaped this way, is in garagebridge.wired.
"""

from __future__ import annotations

import abc

from ..iot import ProbeResult


class DoorPins(abc.ABC):
    """What the bridge is wired to: two sensors and one dry contact."""

    @property
    @abc.abstractmethod
    def closed(self) -> bool:
        """Is the reed at the floor made.

        THE AUTHORITATIVE BIT. Every safety argument in this project
        rests on the bridge being unable to be wrong about closed versus
        not-closed, and this is where that comes from. The switch is
        wired so that any failure - a cut wire, a loose terminal, a dead
        reed, a magnet that fell off - reads as NOT closed. There is no
        fault that can report a door shut when it is open.
        """

    @property
    @abc.abstractmethod
    def fully_open(self) -> bool:
        """Is the reed at the open position made.

        The sensor the Meross never had, and the reason this door knows
        where it is instead of timing a stopwatch. Arrival at the top is
        now observed.

        Its failure direction is the opposite of [closed]'s on the
        hardware actually fitted - see the wired door's own notes. That
        asymmetry is survivable only because this bit is never consulted
        about whether the door is shut.
        """

    @abc.abstractmethod
    async def pulse(self) -> None:
        """Close the contact for a moment, exactly like the wall button.

        One press. Not "open the door", not "set a state" - the opener
        decides what a press means, from its single button, as it always
        has. This is the thing the MSG100 could not do on demand and the
        whole reason for the move.
        """

    @property
    def simulated(self) -> bool:
        """Whether there is nothing on the end of these wires.

        Asked of the pins because that is whose fact it is, and reported
        to clients because a tile for a door that does not exist should
        say so. A device that could be TOLD whether it was simulated is
        a device that can be told wrongly.
        """
        return False

    async def probe(self) -> ProbeResult:
        """Whether there is anything on the end of the wires.

        Concrete, because a wired door has no network to be absent from
        and the honest default is short. An implementation that can say
        something better overrides it.
        """
        return ProbeResult(True, "wired to this bridge")

    async def aclose(self) -> None:
        """Release the pins. Nothing, by default."""
