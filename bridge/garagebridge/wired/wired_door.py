"""A garage door wired straight to the bridge: two sensors and a contact.

WHAT MAKES IT DIFFERENT FROM DoorController, and it is not the brand of
hardware - it is that this door can SEE where it is.

DoorController exists for an opener whose position must be inferred: one
reed switch reporting shut-or-not, a relay, and a stopwatch. Everything
awkward about it follows from that. It dead-reckons a position from
presses it issued, it decides a door has arrived because a timer expired,
and it invents a close-failure from the same timer. None of that is a
design choice; it is the best anybody can do with one bit.

With a sensor at each end there is no inference to make:

    ARRIVAL IS OBSERVED.  The door is open because the top switch says
                          so, not because twelve seconds elapsed. No
                          grace period, no travel estimate deciding
                          truth.
    DIRECTION IS OBSERVED. Which way it is going comes from which sensor
                          it DEPARTED, not from which press we sent. A
                          door that left the floor is going up whoever
                          started it.
    OUTSIDERS ARE VISIBLE. Which follows from the two above. The wall
                          button, the remote and the opener's own
                          fifteen-minute overtime close all move the
                          door, and all three change a sensor. On the
                          Meross path they were invisible until
                          something thought to ask, which is how a tile
                          came to be confidently wrong.

WHAT IS STILL INFERRED, said plainly because it is the only thing left.
A door standing part way between the two sensors has no switch to leave.
Press it and nothing observable changes until it reaches an end, so for
that one journey the position comes from our own press. It resolves the
moment the door arrives anywhere, and an outside press during it is
invisible - the residue of a problem that used to be the whole picture.

NO PULSE SPACING. The Meross path holds the door for 1.5s after every
press, because a pulse it assumed had landed was worse than one it never
sent. A dry contact lands or it does not, and the owner has confirmed at
the wall that this opener stops and reverses immediately. The opener's
own debounce is real and belongs to the opener; nothing above it needs
to add more.

Its family, and why it is shaped this way, is in garagebridge.wired.
"""

from __future__ import annotations

import asyncio
import logging

from ..device import Clock
from ..doorstate import Direction, DoorPosition, DoorStatus, NextAction
from ..garagedoor import GarageDoor, PressInterlock, PressOutcome, PressResult
from ..iot import ProbeResult
from .door_pins import DoorPins

# How long past the expected arrival before a close that has not landed
# is called a failure. The bridge's own tolerance of a slow door rather
# than a fact about anybody's, which is why the Add form does not ask.
DEFAULT_CLOSE_GRACE_SECONDS = 5.0


class WiredDoor(GarageDoor):
    """Two reed switches, one dry contact, and no guessing."""

    def __init__(
        self,
        pins: DoorPins,
        clock: Clock,
        identifier: str = "garage",
        name: str = "Garage",
        open_seconds: float = 12.0,
        close_seconds: float = 11.0,
        close_grace_seconds: float = DEFAULT_CLOSE_GRACE_SECONDS,
        confirm_window_seconds: float = 120.0,
        logger: logging.Logger | None = None,
    ) -> None:
        self._pins = pins
        self._clock = clock
        self._identifier = identifier
        self._name = name
        self._open_seconds = open_seconds
        self._close_seconds = close_seconds
        self._close_grace = close_grace_seconds
        self._interlock = PressInterlock(clock, confirm_window_seconds)
        self._log = logger or logging.getLogger(__name__)
        self._lock = asyncio.Lock()

        self._position = DoorPosition.UNKNOWN
        # Which way it departed, which is the only thing that says what
        # a door standing part way will do next.
        self._heading = Direction.NONE
        self._position_since = clock.monotonic()
        # Whether the door is BELIEVED to be travelling, and since when.
        #
        # A belief rather than a reading, because between the two
        # switches there is nothing to read. It is set when something
        # starts the door - our press, or a switch letting go - and
        # cleared when something stops it. The switches correct it at
        # either end.
        self._moving = False
        self._travelling_since = clock.monotonic()
        # When a close we started is overdue. A close that has not
        # landed by then has failed wherever the door ended up: stalled
        # part way, or reversed off an obstruction and standing open
        # again, which erases its own evidence.
        self._close_due_at: float | None = None
        self._close_failed = False
        # The previous reading, so a DEPARTURE can be recognised. A
        # sensor going from made to not-made is the event this door
        # learns direction from.
        self._was_closed: bool | None = None
        self._was_open: bool | None = None
        # Both switches made at once is physically impossible, so it is
        # a wiring fault rather than a position. Reported rather than
        # resolved: a door nobody can place is not a door to press.
        self._impossible = False

    # -- identity ----------------------------------------------------------

    @property
    def identifier(self) -> str:
        return self._identifier

    @property
    def name(self) -> str:
        return self._name

    async def probe(self) -> ProbeResult:
        if self._impossible:
            return ProbeResult(
                False, "both sensors made at once - check the wiring"
            )
        return await self._pins.probe()

    async def aclose(self) -> None:
        await self._pins.aclose()

    async def report(self) -> dict:
        """The family's answer, plus whether any of it is real.

        The flag comes from the PINS, not from a constructor argument -
        a door that could be told it was simulated is a door that can be
        told wrongly, and the wrong way round is a tile that says
        "pretend" over an opener that is about to move.
        """
        report = await super().report()
        if self._pins.simulated:
            report["simulated"] = True
        return report

    # -- looking -----------------------------------------------------------

    async def refresh(self) -> DoorStatus:
        """Read both switches and say what the door is.

        No network, so there is no unreachable case and no backoff: the
        pins answer or the process is not running. Which is why this
        does not have DoorController's online tracking - there is
        nothing for it to track.
        """
        closed = self._pins.closed
        fully_open = self._pins.fully_open
        now = self._clock.monotonic()

        self._impossible = closed and fully_open
        if self._impossible:
            self._log.warning("both door sensors made at once - wiring fault")
            self._settle(DoorPosition.UNKNOWN, Direction.NONE, now)
        else:
            self._note_departures(closed, fully_open, now)
            self._place(closed, fully_open, now)

        self._was_closed, self._was_open = closed, fully_open
        return self.status

    def _note_departures(self, closed: bool, fully_open: bool, now: float) -> None:
        """A switch letting go is how this door learns which way it went.

        The one event that needs the PREVIOUS reading, and the reason
        direction here is observation rather than dead reckoning. It
        does not matter who started the door - us, the wall button, the
        remote, or the opener closing itself on a timer. It left the
        floor, so it is going up.

        THE CLOCK IS NOT RESTARTED IF WE ALREADY KNEW. Nothing polls
        here, so a departure is noticed whenever something next looks,
        which can be long after it happened. Treating that moment as the
        start of the travel made a door that stopped twelve seconds ago
        report itself as still opening forever, because every read
        pushed its own deadline out of reach. A departure confirming
        what we already believed changes the heading and nothing else.
        """
        if self._was_closed and not closed:
            self._depart(Direction.UP, now)
        elif self._was_open and not fully_open:
            self._depart(Direction.DOWN, now)

    def _depart(self, heading: Direction, now: float) -> None:
        if self._moving and self._heading is heading:
            return
        self._heading = heading
        self._moving = True
        self._travelling_since = now

    def _place(self, closed: bool, fully_open: bool, now: float) -> None:
        """Where the door is, which is mostly just reading the switches."""
        if closed:
            # Arrived. Whatever we feared about the last close is over.
            self._close_failed = False
            self._close_due_at = None
            self._moving = False
            self._settle(DoorPosition.CLOSED, Direction.NONE, now)
            return

        if fully_open:
            # Standing open. If a close was due, it did not land - this
            # is the obstruction that reversed all the way back up, and
            # it is the one failure that hides itself by looking normal.
            self._note_any_close_failure(now)
            self._moving = False
            self._settle(DoorPosition.OPEN, Direction.NONE, now)
            return

        # Between the two. The switches have nothing more to say, so
        # the only question left is whether it is still moving - and
        # that is a belief, because nothing between the ends can be
        # read. See _moving.
        self._note_any_close_failure(now)

        if not self._moving or self._heading is Direction.NONE:
            # Standing part way. Either something stopped it, or this
            # bridge started up to find it like this and cannot say
            # which way it had been going.
            self._settle(DoorPosition.STOPPED, self._heading, now)
            return

        if now - self._travelling_since >= self._travel_for(self._heading):
            # It should have reached a switch and has not, so whatever
            # it was doing is over. Believing otherwise is how a tile
            # goes on reporting a door as moving indefinitely.
            self._moving = False
            self._settle(DoorPosition.STOPPED, self._heading, now)
            return

        self._settle(
            DoorPosition.OPENING
            if self._heading is Direction.UP
            else DoorPosition.CLOSING,
            self._heading,
            now,
        )

    def _note_any_close_failure(self, now: float) -> None:
        """A close we started that has not landed, wherever it ended up.

        Deliberately not "stalled part way": an opener meeting something
        solid runs all the way back open, so the door can be standing
        exactly where it started with nothing visibly wrong. The test is
        simply that a close was due and the floor switch is not made.
        """
        if self._close_due_at is None or now < self._close_due_at:
            return
        self._close_due_at = None
        self._close_failed = True
        self._log.warning("close did not complete")

    def _settle(
        self, position: DoorPosition, heading: Direction, now: float
    ) -> None:
        if position is not self._position:
            self._log.info(
                "door %s -> %s", self._position.value, position.value
            )
            self._position = position
            self._position_since = now
        self._heading = heading

    def _travel_for(self, heading: Direction) -> float:
        return self._open_seconds if heading is Direction.UP else self._close_seconds

    @property
    def status(self) -> DoorStatus:
        return DoorStatus(
            position=self._position,
            next_action=self._next_action(),
            direction=self._heading,
            # A wired door is online whenever the bridge is. There is no
            # wire between here and the pins that can be unplugged
            # without the process going with it.
            online=True,
            sensor_closed=self._position is DoorPosition.CLOSED,
            seconds_in_position=self._clock.monotonic() - self._position_since,
            close_failed=self._close_failed,
            travel_seconds=self._travel_for(self._heading),
            offers_a_press=not self._impossible,
        )

    def _next_action(self) -> NextAction:
        """What the opener will do with the next press.

        It alternates, and because this door can see both ends the
        ladder is short and has no unknowns in it worth apologising for.
        It is NOT the ladder in garagebridge.presses: that one is shaped
        for a door which cannot see its top, so it carries branches for
        NOT_CLOSED and for a direction nobody observed. Here the open
        position is real and the direction was watched.
        """
        if self._impossible:
            return NextAction.UNKNOWN
        if self._position is DoorPosition.CLOSED:
            return NextAction.OPEN
        if self._position is DoorPosition.OPEN:
            return NextAction.CLOSE
        if self._position.is_moving:
            return NextAction.STOP
        if self._heading is Direction.UP:
            return NextAction.CLOSE
        if self._heading is Direction.DOWN:
            return NextAction.OPEN
        return NextAction.UNKNOWN

    # -- acting ------------------------------------------------------------

    async def press(
        self,
        intent: NextAction | None = None,
        hold_seconds: float = 0.0,
        open_guard_seconds: float = 0.0,
    ) -> PressOutcome:
        """One pulse, unless a person needs protecting from it.

        The two pauses and the premise check are PressInterlock's, so
        they behave identically to every other door in this bridge - the
        client's press routine is written against one contract and must
        not be able to tell which hardware answered.

        `open_guard_seconds` is honoured as the caller's standing
        instruction. It applies to one press only: the one that lifts a
        SHUT door off the floor, which is observable here rather than
        inferred, because the closed switch was made when it went out.
        """
        async with self._lock:
            await self.refresh()

            if self._impossible:
                self._log.info("refusing a press - both sensors are made")
                return PressOutcome(PressResult.OFFLINE, self.status)

            left = self._interlock.holding_for()
            if left > 0:
                self._log.info("press held: %.1fs left", left)
                return PressOutcome(
                    PressResult.HELD,
                    self.status,
                    self._interlock.held_interruption,
                    seconds_remaining=left,
                )

            interruption = self._interlock.disagreement(
                intent=intent,
                expected=self._next_action(),
                position=self._position,
                sensor_closed=self._position is DoorPosition.CLOSED,
            )
            if interruption is not None:
                self._interlock.interrupted(hold_seconds, interruption)
                self._log.info(
                    "press interrupted: %s (holding %.1fs)",
                    interruption.message,
                    hold_seconds,
                )
                return PressOutcome(PressResult.INTERRUPTED, self.status, interruption)

            self._interlock.honoured()

            was_shut = self._position is DoorPosition.CLOSED
            await self._pins.pulse()
            self._expect(was_shut)

            if was_shut and open_guard_seconds > 0:
                self._log.info("opening - guarded for %.1fs", open_guard_seconds)
                self._interlock.settling(open_guard_seconds)

            self._log.info("pressed -> %s", self._position.value)
            return PressOutcome(PressResult.PRESSED, self.status)

    def _expect(self, was_shut: bool) -> None:
        """Believe what the pulse started, until a switch says otherwise.

        The ONLY dead reckoning in this class, and it is short-lived:
        the sensors confirm or correct it within a second at either end
        of the travel. The one case it has to carry is a door standing
        part way, where no switch will change until it arrives.
        """
        now = self._clock.monotonic()
        position, heading = self._started_by(was_shut)
        self._moving = position.is_moving
        if self._moving:
            self._travelling_since = now
        if position is DoorPosition.CLOSING:
            self._close_due_at = now + self._close_seconds + self._close_grace
        self._settle(position, heading, now)

    def _started_by(self, was_shut: bool) -> tuple[DoorPosition, Direction]:
        if was_shut:
            return DoorPosition.OPENING, Direction.UP
        if self._position is DoorPosition.OPEN:
            return DoorPosition.CLOSING, Direction.DOWN
        if self._position.is_moving:
            # Stops dead, partway, and KEEPS its direction - the press
            # after it alternates off whichever way it had been going.
            return DoorPosition.STOPPED, self._heading
        if self._heading is Direction.UP:
            return DoorPosition.CLOSING, Direction.DOWN
        if self._heading is Direction.DOWN:
            return DoorPosition.OPENING, Direction.UP
        # Part way with no observed heading. The pulse starts the motor;
        # which way it goes is the opener's business and is not promised.
        return DoorPosition.MOVING, Direction.NONE
