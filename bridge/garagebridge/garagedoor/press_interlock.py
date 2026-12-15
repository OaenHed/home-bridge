"""Whether a press is honoured at all, and for how long it is not.

FAMILY POLICY, NOT HARDWARE. Everything in here is about the person
holding the button - a beat to notice the door did something unexpected,
a window in which a second press counts as "yes, I meant it", and a check
on what the press was FOR. None of it depends on what is wired to the
opener, and all of it is part of the contract the client's press routine
is written against.

It lived inside DoorController, which is one implementation of one kind
of door, so a second door had to either reimplement it or inherit a
machine built for dead reckoning. Reimplementing is how two doors come
to flash for different lengths or honour a confirmation one of them has
forgotten, and the client cannot tell them apart - it sees one API.

So the two pauses live here, once, and a door asks.

WHAT IT DELIBERATELY DOES NOT KNOW: how to read a sensor, what the
positions mean, or what the next press will do. It is told the answers
to those - see `disagreement` - because they belong to the door.
"""

from __future__ import annotations

from ..device import Clock
from ..doorstate import DoorPosition, Interruption, NextAction


class PressInterlock:
    """The two pauses a press can earn, and the premise it declares."""

    def __init__(
        self,
        clock: Clock,
        # Two minutes, not thirty seconds. The offer has to survive
        # somebody reading a warning, deciding, and reaching for the
        # screen - a machine-scale timeout turns a considered second
        # press into a fresh interruption with nothing explaining why.
        confirm_window_seconds: float = 120.0,
    ) -> None:
        self._clock = clock
        self._confirm_window = confirm_window_seconds
        # Set when a press was interrupted. While it holds, the next
        # press goes through whatever it declares - the driver has now
        # been shown the real state and pressed anyway, which is the
        # informed press the interrupt existed to get.
        self._confirm_until = 0.0
        # Set alongside it. Nothing at all is honoured until this passes.
        self._hold_until = 0.0
        # Kept so a press during the hold can be answered with the reason
        # it is being held, rather than a bare refusal. The caller may be
        # a different client from the one that was told the first time.
        self._held_interruption: Interruption | None = None

    @property
    def confirm_seconds(self) -> float:
        return self._confirm_window

    @property
    def held_interruption(self) -> Interruption | None:
        return self._held_interruption

    def holding_for(self) -> float:
        """Seconds left of the pause, or 0.0 if nothing is being held.

        Checked BEFORE anything else a press might consider, including
        what it declares. A press during the hold is refused on the
        grounds of the clock alone - re-examining the door first would
        let a press that happens to agree slip through the pause, and
        the pause is not about agreement. It is about somebody who
        cannot see the door being given time after it did something they
        did not expect.

        A REFUSED PRESS HAS NO EFFECTS. None at all: it does not move
        the door, does not set a hold, does not reset one, and its own
        hold_seconds is discarded unread. Everything else follows from
        that single rule rather than being a rule of its own - drumming
        on the button can neither extend the pause nor cut it short.
        Nothing is queued either: a press banked here and honoured at
        the end is the very reflex the pause exists to break, arriving
        three seconds late.

        The hold applies to EVERYONE. It is a lock on the door, not on a
        button. Two people in two cars, or one person with the app open
        and a widget on the home screen - a pause that only stopped the
        surface that caused it would leave the door open to every other
        one, and the hazard is a person standing underneath, who does
        not care which phone pressed.
        """
        return max(0.0, self._hold_until - self._clock.monotonic())

    def disagreement(
        self,
        intent: NextAction | None,
        expected: NextAction,
        position: DoorPosition,
        sensor_closed: bool,
    ) -> Interruption | None:
        """Whether this press is for something the door is not ready for.

        The hazard is habit, not staleness. Somebody is working in the
        garage with the door up; a driver arrives and presses the button
        because that is what you do when you get home. The screen may
        well be correct and may well read "Close" - the press is still
        wrong, because the person pressing it wanted the door OPEN and
        it already is. Honouring it brings the door down on whoever is
        under it.

        So the premise checked is what the press is FOR, not what the
        app happens to be displaying. For a garage door that is "open",
        and a door that is not shut fails it.

        None means go ahead. Three ways to get there:

        No intent declared - the caller is not claiming anything, so
        there is nothing to be wrong about. The wall button in the
        garage is used by someone who can see the door.

        A confirmation is outstanding - the previous press was
        interrupted, the driver was shown the truth, and this is the
        deliberate second press. It is honoured whatever it declares.

        The caller's expectation matches what the next press will
        ACTUALLY do. `expected` is the DOOR's answer to that, passed in
        rather than worked out here: an earlier version kept a separate
        table of which positions each intent required, which disagreed
        with the door's own answer for a door stopped partway and
        rejected presses the caller had offered correctly. One state
        machine, one answer, and it is not this object's.

        UNKNOWN never matches: if the door cannot say what a press does,
        it cannot confirm the caller is right about it.
        """
        if intent is None:
            return None

        if self._clock.monotonic() < self._confirm_until:
            return None

        if intent is expected and expected is not NextAction.UNKNOWN:
            return None

        return Interruption(
            message=self._message_for(position),
            recovery_action=expected,
            sensor_closed=sensor_closed,
            confirm_seconds=self._confirm_window,
        )

    def interrupted(self, hold_seconds: float, because: Interruption) -> None:
        """Arm the pause an interrupted press earned.

        `hold_seconds` is the CALLER's number, honoured as given. The
        pause is a human decision - a beat to notice the door did
        something unexpected - made by the surface a human is looking
        at, and a different surface may want a different one. Nothing
        physical governs it, and there is no floor: a caller that asks
        for nothing gets no hold, which is its own bug to fix. The
        bridge respects what it was told rather than second-guessing it.

        The caller is also already counting it, because the screen
        flashes for exactly this long. A second copy here would be two
        numbers obliged to agree with nothing obliging them, which is
        how a thirty-second confirm window ended up behind a six-second
        notice.
        """
        now = self._clock.monotonic()
        self._hold_until = now + hold_seconds
        self._confirm_until = now + self._confirm_window
        self._held_interruption = because

    def honoured(self) -> None:
        """A press is going through. Nothing is outstanding any more."""
        self._confirm_until = 0.0
        self._hold_until = 0.0
        self._held_interruption = None

    def settling(self, seconds: float) -> None:
        """Hold the door for a moment after a press that DID land.

        Nothing to do with attention - this is the hardware's own
        recovery, and the door decides how long. See the callers.
        """
        self._held_interruption = None
        self._hold_until = self._clock.monotonic() + seconds

    @staticmethod
    def _message_for(position: DoorPosition) -> str:
        """What the door is, phrased as the correction it is.

        "Already open" rather than "Open", because the point being made
        is that it is not what you thought.
        """
        return {
            DoorPosition.CLOSED: "Already closed",
            DoorPosition.OPENING: "Already opening",
            DoorPosition.OPEN: "Already open",
            DoorPosition.CLOSING: "Already closing",
            DoorPosition.MOVING: "Already moving",
            DoorPosition.STOPPED: "Stopped partway",
            DoorPosition.NOT_CLOSED: "Already open",
            DoorPosition.UNKNOWN: "Position unknown",
        }[position]
