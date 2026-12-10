"""A fake MSG100, quirks and all.

Its family, and why it is shaped this way, is in garagebridge.simulated.
"""

from __future__ import annotations

from ..device import Clock, DoorDevice, SensorReading
from ..door_controller import DEFAULT_PULSE_SPACING_SECONDS
from ..doorstate import Direction, DoorPosition
from ..iot import ProbeResult


CLOSED_ENOUGH = 0.01


# What a logic board does with a trigger that arrives too soon: nothing.
# Imitated here because the bridge was caught by it on a real opener -
# see _pulse. Deliberately shorter than the controller's own spacing, so
# the margin between "the bridge will not send it" and "the opener would
# have eaten it" is visible rather than exactly nil.
OPENER_DEBOUNCE_SECONDS = DEFAULT_PULSE_SPACING_SECONDS / 3


OBSTRUCTION_AT = 0.5


class SimulatedDoorDevice(DoorDevice):
    def __init__(
        self,
        clock: Clock,
        travel_seconds: float = 15.0,
        # Which state it is found in. Closed is the ordinary case and the
        # default; a door that starts open exists so a bridge offering
        # several simulated doors can show a client more than one tile
        # state at once, without anything having to be pressed first.
        starts_open: bool = False,
        # Whether a request reaches the opener as a button press.
        #
        # False by default, because the hardware this bridge is wired to
        # is an MSG100 and it cannot. True models a dry contact across
        # the opener's button terminals - which is what the wall button
        # is - and is how a test exercises the states a Meross door can
        # no longer reach, STOPPED among them.
        pulses: bool = False,
        # How long this fake module holds what it was last told before
        # settling back onto its reed switch. See request.
        #
        # UNKNOWN, and bounded rather than measured. The real module
        # dropped a repeat at 5.1 seconds and acted on one at 28, and
        # its own reported "door duration" of 5 governed neither. This
        # figure sits between the two so that both observed behaviours
        # are reachable from a test; nothing depends on it being right,
        # because nothing in the bridge predicts from it.
        repeat_window_seconds: float = 20.0,
    ) -> None:
        self._clock = clock
        self._travel_seconds = travel_seconds
        self._pulses = pulses
        self._repeat_window = repeat_window_seconds
        # What the module is holding, and when it was told. See request:
        # this, not the reed switch, is what a command has to differ
        # from while it is fresh.
        self._last_told: DoorPosition | None = None
        self._last_told_at = clock.monotonic()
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

    @property
    def pulses(self) -> bool:
        """What it was built as. A fake MSG100 unless told otherwise.

        The default is the limitation, deliberately: a simulator that
        could do what the real module cannot would let a test pass over
        the exact fault that put a door on the floor.
        """
        return self._pulses

    def wall_button(self) -> None:
        """Somebody in the garage pressed the button on the wall.

        A pulse, straight to the opener, past the module entirely -
        which is what that button is. It exists here because the module
        cannot deliver one, so this is now the ONLY way a door gets
        stopped part way, and a test that needs one standing half open
        has to say who stopped it.

        The remote is the same thing and needs no second method.
        """
        self._pulse()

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
        """One press of the wall button, or none if it came too soon.

        A real logic board ignores a trigger on the heels of the last
        one, and this imitates that because the bridge got caught by it:
        a door stopped halfway, pressed again a second later, and the
        opener ate the press while the bridge spent a travel time
        describing a door that never moved.

        Shorter than DEFAULT_PULSE_SPACING_SECONDS on purpose. The
        controller's spacing is what keeps a press from ever reaching
        this window; the two being equal would make that margin
        invisible, and a simulator that only just fails to reproduce a
        fault is no better than one that cannot.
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
            going = Direction.DOWN if self._last_direction is Direction.UP else Direction.UP

        self._moving = going
        self._last_direction = going
        if going is Direction.DOWN and self.obstruct_next_close:
            self._obstructing = True
            self.obstruct_next_close = False

    # -- the MSG100 in front of it ---------------------------------------

    async def probe(self) -> ProbeResult:
        """Always there, and says which kind of there it is.

        The honest answer for a simulation is not "reachable" on its own -
        that reads like hardware was found. There is nothing on the
        network to find, and somebody looking at a device that will not
        move needs to be told that before they go hunting for it.
        """
        return ProbeResult(True, "simulated - there is no hardware to find")

    async def read(self) -> SensorReading:
        self._advance()
        return SensorReading(fully_closed=self._travel <= CLOSED_ENOUGH)

    async def request(self, target: DoorPosition) -> None:
        """Fires the relay only when the state is new on BOTH counts.

        Two things make a state old to this module, and a command has to
        be new to both of them or nothing happens:

            the reed switch   "be open" does nothing while the switch
                              reads not-closed, and "be closed" does
                              nothing while it reads closed
            the last command  a repeat of what it was last told does
                              nothing, until it forgets

        Both halves were established at the real door, and the second
        was learnt the expensive way. This used to compare against the
        switch alone, which is right for a door at rest and wrong for a
        door in motion: a closing door reads not-closed, so "closed"
        looked like a change and fired here, while the real module -
        still holding the "closed" it had been given seconds earlier -
        did nothing and let the door run to the floor.

        A door on its way down is caught by both at once, which is why
        no single command can stop one. See presses.py for the way out.
        """
        self._advance()
        if self._pulses:
            # A contact, not a state machine. It closes whenever it is
            # told to, which is the whole of what a dry contact does.
            self._pulse()
            return

        settled = (
            DoorPosition.CLOSED
            if self._travel <= CLOSED_ENOUGH
            else DoorPosition.OPEN
        )
        fires = target is not settled and target is not self._remembered()

        # Remembered whether or not it fired. A command the module
        # ignored is still the last thing it was told, and that is the
        # whole of what makes the two-command form work.
        self._last_told = target
        self._last_told_at = self._clock.monotonic()

        if fires:
            self._pulse()
        # Otherwise: silence. Nothing observable says the press did
        # nothing, which is the entire difficulty with this device.

    def _remembered(self) -> DoorPosition | None:
        """The last command, while it is still fresh enough to matter."""
        if self._last_told is None:
            return None
        if self._clock.monotonic() - self._last_told_at >= self._repeat_window:
            return None
        return self._last_told
