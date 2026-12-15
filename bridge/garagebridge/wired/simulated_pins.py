"""Two reed switches and a relay, on a door that only exists in memory.

THE IDEAL HARDWARE, deliberately. Where the Meross simulation models a
module that drops commands it finds uninteresting, this models the thing
being built: a dry contact that fires every single time, and a sensor at
each end of the travel reporting what is actually there.

That is the point of it. The whole wired door can be developed, pressed,
stopped part way, reversed and driven from a real client before a single
wire goes through the wall - and the behaviour a test sees here is the
behaviour the hardware will have, not a workaround for firmware.

The door underneath is the shared SimulatedOpener, so how a garage door
moves is described once and these pins only report on it.

Its family, and why it is shaped this way, is in garagebridge.wired.
"""

from __future__ import annotations

import asyncio

from ..device import Clock
from ..iot import ProbeResult
from ..simulated import SimulatedOpener
from .door_pins import DoorPins


class SimulatedPins(DoorPins):
    """Perfect sensors and a relay that never misses."""

    def __init__(
        self,
        clock: Clock,
        travel_seconds: float = 15.0,
        starts_open: bool = False,
        # Whether an await actually sleeps. False under a fake clock,
        # where sleeping would stall a test for real seconds while the
        # clock it is watching does not move.
        real_time: bool = False,
    ) -> None:
        self.opener = SimulatedOpener(
            clock=clock, travel_seconds=travel_seconds, starts_open=starts_open
        )
        self._real_time = real_time

    @property
    def closed(self) -> bool:
        return self.opener.fully_closed

    @property
    def fully_open(self) -> bool:
        return self.opener.fully_open

    @property
    def simulated(self) -> bool:
        return True

    async def pulse(self) -> None:
        """Always fires. The relay has no opinion about the request.

        Contrast SimulatedDoorDevice.request, which models a module that
        compares the command against the reed switch and against what it
        was last told, and silently does nothing when neither has
        changed. That asymmetry is why a closing door could not be
        stopped. A contact across the button terminals has no state to
        compare anything to.

        The opener's own debounce still applies - a trigger arriving on
        the heels of the last one is eaten by the logic board, which is
        real and belongs to the opener rather than to us.
        """
        if self._real_time:
            await asyncio.sleep(0)
        self.opener.press()

    async def probe(self) -> ProbeResult:
        """Honest about being a simulation.

        "Reachable" on its own would read like hardware was found.
        There is nothing on the end of these pins and saying so is the
        most useful thing it can report.
        """
        return ProbeResult(True, "simulated - no hardware on these pins")

    # -- for tests and for the client, which needs something to look at ---

    def wall_button(self) -> None:
        """Somebody in the garage pressed the button on the wall.

        Identical to a pulse as far as the opener is concerned, and that
        is the interesting part: with sensors at both ends the bridge
        SEES the result. On the Meross path an outside press was
        invisible until something thought to ask.
        """
        self.opener.press()
