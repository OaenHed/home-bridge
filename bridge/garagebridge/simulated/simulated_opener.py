"""A fake Chamberlain, with its wall-button terminals exposed.

THE OPENER ONLY. Not the module in front of it, not the sensors behind
it - just the motor, the logic board and the two screws a button goes
across. One press is all it offers, which is all the real one offers.

It was inside SimulatedDoorDevice, mixed in with the MSG100's own
behaviour, and the two are not the same thing. The module's quirks are
Meross's; the alternating, the stopping dead partway and the reversal
off an obstruction belong to the opener and are identical whatever is
wired to it. Two simulations now want them - the Meross path and the
wired one - and one fake door is better than two that can disagree about
how a garage door moves.

Its family, and why it is shaped this way, is in garagebridge.simulated.
"""

from __future__ import annotations

from ..device import Clock
from ..door_controller import DEFAULT_PULSE_SPACING_SECONDS
from ..doorstate import Direction

CLOSED_ENOUGH = 0.01

# What a logic board does with a trigger that arrives too soon: nothing.
# Imitated here because the bridge was caught by it on a real opener -
# see press. Deliberately shorter than the controller's own spacing, so
# the margin between "the bridge will not send it" and "the opener would
# have eaten it" is visible rather than exactly nil.
OPENER_DEBOUNCE_SECONDS = DEFAULT_PULSE_SPACING_SECONDS / 3
OBSTRUCTION_AT = 0.5


class SimulatedOpener:
    """The motor and the logic board. Press it and it does one thing."""

    def __init__(
        self,
        clock: Clock,
        travel_seconds: float = 15.0,
        # Which state it is found in. Closed is the ordinary case and the
        # default; a door that starts open exists so a bridge offering
        # several simulated doors can show a client more than one tile
        # state at once, without anything having to be pressed first.
        starts_open: bool = False,
    ) -> None:
        self._clock = clock
        self._travel_seconds = travel_seconds
        # Far enough back that the first press is never swallowed. A
        # simulated door that ignored its own first pulse would be
        # reproducing a fault nobody has.
        self._last_pulse = clock.monotonic() - OPENER_DEBOUNCE_SECONDS
        self._travel = 1.0 if starts_open else 0.0  # 0.0 shut, 1.0 fully open
        self._moving = Direction.NONE
        # Whichever way it must have been travelling to get where it is.
        # The opener alternates off this, so a door found open offers
        # "Close" exactly as the real one does.
        self._last_direction = Direction.UP if starts_open else Direction.DOWN
        self._updated_at = clock.monotonic()
        self.obstruct_next_close = False
        self._obstructing = False

    # -- what anything wired to it can see --------------------------------

    @property
    def travel_fraction(self) -> float:
        """0.0 shut, 1.0 fully open. Nothing real can read this."""
        self._advance()
        return self._travel

    @property
    def is_moving(self) -> bool:
        self._advance()
        return self._moving is not Direction.NONE

    @property
    def direction(self) -> Direction:
        self._advance()
        return self._moving

    @property
    def fully_closed(self) -> bool:
        """What a reed switch at the floor would see."""
        return self.travel_fraction <= CLOSED_ENOUGH

    @property
    def fully_open(self) -> bool:
        """What a reed switch at the open position would see.

        The real one has no such switch, which is the whole reason the
        bridge had to time its openings. A wired door gets one.
        """
        return self.travel_fraction >= 1.0

    # -- the one thing it offers -------------------------------------------

    def press(self) -> None:
        """One press of the wall button, or none if it came too soon.

        A real logic board ignores a trigger on the heels of the last
        one, and this imitates that because the bridge got caught by it:
        a door stopped halfway, pressed again a second later, and the
        opener ate the press while the bridge spent a travel time
        describing a door that never moved.

        Shorter than DEFAULT_PULSE_SPACING_SECONDS on purpose. A caller's
        own spacing is what keeps a press from ever reaching this window;
        the two being equal would make that margin invisible, and a
        simulator that only just fails to reproduce a fault is no better
        than one that cannot.
        """
        now = self._clock.monotonic()
        if now - self._last_pulse < OPENER_DEBOUNCE_SECONDS:
            return
        self._last_pulse = now

        self._advance()

        if self._moving is not Direction.NONE:
            self._moving = Direction.NONE  # stops dead, partway
            return

        if self._travel <= CLOSED_ENOUGH:
            going = Direction.UP
        elif self._travel >= 1.0:
            going = Direction.DOWN
        else:
            going = (
                Direction.DOWN if self._last_direction is Direction.UP else Direction.UP
            )

        self._moving = going
        self._last_direction = going
        if going is Direction.DOWN and self.obstruct_next_close:
            self._obstructing = True
            self.obstruct_next_close = False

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
