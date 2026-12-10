"""A fake MSG100 bolted to a fake Chamberlain, so the whole stack runs
before the hardware arrives.

Two classes, and the difference matters:

    SimulatedDoorDevice   the fake HARDWARE. A DoorDevice, so it goes
                          where an MSG100 goes.
    SimulatedDoor         a whole door, ready to be catalogued. A
                          GarageDoor in its own right, which is what
                          lets a bridge offer one BESIDE a real door
                          rather than putting the real door into a mode.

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

import logging

from .controller import (
    DEFAULT_CLOSE_GRACE_SECONDS,
    DEFAULT_PULSE_SPACING_SECONDS,
    DoorController,
)
from .declared import DeviceSpec
from .device import Clock, DoorDevice, SensorReading
from .doorstate import Direction, DoorPosition
from .drivers import DeviceDriver
from .fields import BOOLEAN, Field, FieldSet
from .garagedoor import DOOR_FIELDS, GarageDoor
from .iot import IoTDevice, ProbeResult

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


class SimulatedDoor(DoorController):
    """A whole garage door with nothing on the end of the wire.

    A device in its own right, not a mode. That distinction is the point
    of the class: simulation used to be a FLAG on a door, so the only way
    to get a fake was to tell the real door it was one - and a config that
    can say "the garage is pretend" is a config that will eventually say
    it by accident, with the opener still wired up. Now a simulated door
    is a separate entry with its own id, and the real door's entry only
    ever describes the real door.

    Which also makes several of them ordinary. A bridge can offer three
    simulated doors, in different states, beside the live one: enough to
    exercise a client's tiles, its ordering and its per-device state
    without anything in the garage moving.

    **A DoorController, deliberately.** Everything about how a press
    behaves - the inference, the interruption, the hold, the travel
    estimate - is identical here and MUST be, because exercising that
    exact path is the entire reason a simulator exists. The only thing
    that differs is what the wire is attached to, so this supplies its own
    device and changes nothing else. A simulated door that behaved like a
    simplified door would be a test of something nobody ships.

    One speed. The simulator travels at `open_seconds` in both
    directions; a real door is slightly quicker to close, and modelling
    that would be a fiction with no sensor to check it against. Closing
    is judged by the reed switch here exactly as it is on the real thing.
    """

    def __init__(
        self,
        clock: Clock,
        identifier: str = "simulated",
        name: str = "Simulated door",
        open_seconds: float = 12.0,
        close_seconds: float = 11.0,
        close_grace_seconds: float = 5.0,
        starts_open: bool = False,
        logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(
            device=SimulatedDoorDevice(
                clock=clock,
                travel_seconds=open_seconds,
                starts_open=starts_open,
            ),
            clock=clock,
            identifier=identifier,
            name=name,
            open_seconds=open_seconds,
            close_seconds=close_seconds,
            close_grace_seconds=close_grace_seconds,
            logger=logger,
        )

    async def report(self) -> dict:
        """The same answer a real door gives, plus the one thing it isn't.

        A fake that is indistinguishable from the real door, offered to a
        client over the same API, is how somebody presses a tile in a car
        park, sees "Opening...", and concludes the garage is broken. So it
        says what it is, and the client may draw that however it likes.

        The real door says nothing: absent means real. One place writes
        this key, which is here - a door that could be told from outside
        whether it was simulated would be a door that could be told
        wrongly.
        """
        return {**await super().report(), "simulated": True}


# Its own field, and the only one a simulated door has beyond what any
# garage door needs. Optional, because closed is the ordinary case.
SIMULATED_DOOR_FIELDS: FieldSet = DOOR_FIELDS.extend(
    Field(
        name="starts_open",
        label="Starts open",
        kind=BOOLEAN,
        required=False,
        default=False,
    ),
)


class SimulatedDoorDriver(DeviceDriver):
    """Offers a door with no hardware, as a thing you can add on purpose.

    Listed beside the real openers rather than hidden behind a developer
    flag. Adding one is how a client change, a second tile or a whole
    screen gets exercised without the garage moving, and the owner is the
    person who most often wants that.
    """

    def __init__(self, clock: Clock, logger: logging.Logger | None = None) -> None:
        self._clock = clock
        self._log = logger or logging.getLogger(__name__)

    @property
    def model_key(self) -> str:
        return "simulation.door"

    @property
    def family(self) -> str:
        return GarageDoor.KIND

    @property
    def family_label(self) -> str:
        return GarageDoor.LABEL

    @property
    def manufacturer(self) -> str:
        # Not a company. It groups the entry under something a person can
        # recognise in a list of makers, and says plainly that nothing is
        # being driven.
        return "Simulation"

    @property
    def model(self) -> str:
        return "Simulated door"

    @property
    def fields(self) -> FieldSet:
        return SIMULATED_DOOR_FIELDS

    @property
    def probeable(self) -> bool:
        """Nothing to search for, by definition."""
        return False

    @property
    def probe_advice(self) -> str:
        """Not the inherited "ask the manufacturer": there is no
        manufacturer, and nothing to look up. Everything a simulated door
        needs is a decision rather than a fact."""
        return (
            "A simulated door has no hardware, so there is nothing to "
            "search for. Choose the times you want it to pretend to take."
        )

    def build(self, spec: DeviceSpec) -> IoTDevice:
        values = spec.values
        return SimulatedDoor(
            clock=self._clock,
            identifier=spec.identifier,
            name=spec.name,
            open_seconds=float(values.get("open_seconds", 12.0)),
            close_seconds=float(values.get("close_seconds", 11.0)),
            close_grace_seconds=float(
                values.get("close_grace_seconds", DEFAULT_CLOSE_GRACE_SECONDS)
            ),
            starts_open=bool(values.get("starts_open", False)),
            logger=self._log.getChild(f"door.{spec.identifier}"),
        )
