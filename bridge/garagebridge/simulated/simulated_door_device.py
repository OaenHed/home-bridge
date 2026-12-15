"""A fake MSG100, quirks and all.

Its family, and why it is shaped this way, is in garagebridge.simulated.
"""

from __future__ import annotations

from ..device import Clock, DoorDevice, SensorReading
from ..doorstate import DoorPosition
from ..iot import ProbeResult
from .simulated_opener import SimulatedOpener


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
        self._pulses = pulses
        self._repeat_window = repeat_window_seconds
        # The door itself, which this class is only the module in front
        # of. Everything about how a garage door MOVES belongs to it.
        self._opener = SimulatedOpener(
            clock=clock, travel_seconds=travel_seconds, starts_open=starts_open
        )
        # What the module is holding, and when it was told. See request:
        # this, not the reed switch, is what a command has to differ
        # from while it is fresh.
        self._last_told: DoorPosition | None = None
        self._last_told_at = clock.monotonic()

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
        self._opener.press()

    # -- what the module can see, which it asks the opener ---------------

    @property
    def travel_fraction(self) -> float:
        return self._opener.travel_fraction

    @property
    def is_moving(self) -> bool:
        return self._opener.is_moving

    @property
    def obstruct_next_close(self) -> bool:
        return self._opener.obstruct_next_close

    @obstruct_next_close.setter
    def obstruct_next_close(self, value: bool) -> None:
        self._opener.obstruct_next_close = value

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
        return SensorReading(fully_closed=self._opener.fully_closed)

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
        if self._pulses:
            # A contact, not a state machine. It closes whenever it is
            # told to, which is the whole of what a dry contact does.
            self._opener.press()
            return

        settled = (
            DoorPosition.CLOSED if self._opener.fully_closed else DoorPosition.OPEN
        )
        fires = target is not settled and target is not self._remembered()

        # Remembered whether or not it fired. A command the module
        # ignored is still the last thing it was told, and that is the
        # whole of what makes the two-command form work.
        self._last_told = target
        self._last_told_at = self._clock.monotonic()

        if fires:
            self._opener.press()
        # Otherwise: silence. Nothing observable says the press did
        # nothing, which is the entire difficulty with this device.

    def _remembered(self) -> DoorPosition | None:
        """The last command, while it is still fresh enough to matter."""
        if self._last_told is None:
            return None
        if self._clock.monotonic() - self._last_told_at >= self._repeat_window:
            return None
        return self._last_told
