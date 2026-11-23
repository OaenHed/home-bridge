"""A fake MSG100 bolted to a fake Chamberlain, so the whole stack runs
before the hardware arrives.

Two behaviours have to be modelled or the tests are worthless:

*The opener.* One pulse alternates what it does. From rest it moves the
opposite way to last time; while moving it stops dead partway. That is why
a single button can leave a door half open.

*The MSG100 firmware.* Its API takes an intent - open or close - not a
pulse, and it fires the relay only when that intent disagrees with its reed
switch. Ask it to open a door the switch says is already not-closed and
nothing happens at all. That quirk is the reason DoorController has to
choose its intent based on the sensor rather than on what it wants.
"""

from __future__ import annotations

from .device import Clock, DoorDevice, SensorReading
from .doorstate import Direction, DoorPosition

CLOSED_ENOUGH = 0.01
OBSTRUCTION_AT = 0.5


class SimulatedDoorDevice(DoorDevice):
    def __init__(self, clock: Clock, travel_seconds: float = 15.0) -> None:
        self._clock = clock
        self._travel_seconds = travel_seconds
        self._travel = 0.0  # 0.0 fully closed, 1.0 fully open
        self._moving = Direction.NONE
        # It starts closed, so the last thing it did was travel downwards.
        self._last_direction = Direction.DOWN
        self._updated_at = clock.monotonic()
        self.obstruct_next_close = False
        self._obstructing = False

    # -- inspection helpers, for tests only ------------------------------

    @property
    def travel_fraction(self) -> float:
        self._advance()
        return self._travel

    @property
    def is_moving(self) -> bool:
        self._advance()
        return self._moving is not Direction.NONE

    # -- the physical door ------------------------------------------------

    def _advance(self) -> None:
        """Integrate travel, handling direction changes inside one time step.

        The loop matters: tests jump the clock by a whole travel time at
        once, and a door that reverses off an obstruction has to turn around
        AT the obstruction and spend the remaining time going back up. A
        single-shot calculation teleports it past and lands it closed, which
        is the opposite of what a real opener does.
        """
        now = self._clock.monotonic()
        remaining = now - self._updated_at
        self._updated_at = now

        while remaining > 0 and self._moving is not Direction.NONE:
            reachable = remaining / self._travel_seconds

            if self._moving is Direction.UP:
                room = 1.0 - self._travel
                if reachable < room:
                    self._travel += reachable
                    return
                self._travel = 1.0
                self._moving = Direction.NONE
                remaining -= room * self._travel_seconds
                continue

            if self._obstructing:
                room = self._travel - OBSTRUCTION_AT
                if room <= 0:
                    self._reverse_off_obstruction()
                    continue
                if reachable < room:
                    self._travel -= reachable
                    return
                self._travel = OBSTRUCTION_AT
                remaining -= room * self._travel_seconds
                self._reverse_off_obstruction()
                continue

            room = self._travel
            if reachable < room:
                self._travel -= reachable
                return
            self._travel = 0.0
            self._moving = Direction.NONE
            remaining -= room * self._travel_seconds

    def _reverse_off_obstruction(self) -> None:
        """A real opener meeting something solid runs all the way back up."""
        self._obstructing = False
        self._moving = Direction.UP
        self._last_direction = Direction.UP

    def _pulse(self) -> None:
        """One press of the wall button."""
        self._advance()

        if self._moving is not Direction.NONE:
            self._moving = Direction.NONE  # stops dead, partway
            return

        if self._travel <= CLOSED_ENOUGH:
            going = Direction.UP
        elif self._travel >= 1.0:
            going = Direction.DOWN
        else:
            going = Direction.DOWN if self._last_direction is Direction.UP else Direction.UP

        self._moving = going
        self._last_direction = going
        if going is Direction.DOWN and self.obstruct_next_close:
            self._obstructing = True
            self.obstruct_next_close = False

    # -- the MSG100 in front of it ---------------------------------------

    async def read(self) -> SensorReading:
        self._advance()
        return SensorReading(fully_closed=self._travel <= CLOSED_ENOUGH)

    async def request(self, target: DoorPosition) -> None:
        """Fires the relay only when the intent disagrees with the sensor."""
        self._advance()
        sensor_closed = self._travel <= CLOSED_ENOUGH

        if target is DoorPosition.OPEN and sensor_closed:
            self._pulse()
        elif target is DoorPosition.CLOSED and not sensor_closed:
            self._pulse()
        # Otherwise the firmware believes the door is already there and does
        # nothing. Not an error - just silence.
