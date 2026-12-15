"""A wall button, with the best guess about the door it is wired to.

The hardware offers one act: a pulse. So does this. `press` always pulses -
it never refuses, never decides the door is "already there", and never
second-guesses the driver, because the button screwed to the garage wall
does none of those things either.

Two things make that harder than it sounds.

*The sensor sees one bit.* Fully closed, or not. CLOSED is the only position
ever directly observed; OPENING, OPEN, CLOSING and STOPPED are inference
from presses we issued plus a travel timer. Anyone using the remote or the
wall button changes the door without telling us, so the inference is
best-effort and says so rather than guessing confidently.

*The MSG100 takes a position, not a pulse.* Its API says "the door should
be open" or "the door should be closed", and it throws the relay only when
that disagrees with its own reed switch. So to guarantee a pulse we send
whichever value CONTRADICTS the sensor: "open" when it reads closed,
"close" when it reads anything else. That is the whole trick, and it is why
`press` reads the sensor before it acts.

**Two different things in this file are called an intent, and confusing
them will waste your afternoon:**

    press(intent=...)   what the CALLER believes the press will do. Checked
                        against next_action. A disagreement here is an
                        EXCEPTION - a stale screen, or somebody used the
                        wall button - and it interrupts the press.

    relay_target        the open/closed value sent ON THE WIRE to the
                        MSG100. Deliberately contradicts the sensor EVERY
                        time, by construction. Never seen by the caller and
                        never a sign of anything being wrong.

The first is a safety check. The second is how a position-based API is made
to act like a button. They are unrelated.

**Where this sits.** It is one implementation of GarageDoor (garagedoor.py)
and currently the only one - specifically, the implementation for an opener
whose position must be INFERRED: one reed switch reporting fully-closed, a
relay that pulses, and a stopwatch. None of that is in the interface, so an
opener that reports its own position implements GarageDoor directly and
inherits none of this. What varies by brand is smaller still and sits one
rung below, behind DoorDevice - read the switch, throw the relay - which is
the only part the Meross MSG100 supplies.
"""

from __future__ import annotations

import asyncio
import logging

from .device import Clock, DeviceUnreachable, DoorDevice
from .garagedoor import GarageDoor, PressOutcome, PressResult
from .iot import ProbeResult
from .doorstate import (
    Direction,
    DoorPosition,
    DoorStatus,
    Interruption,
    NextAction,
)
from .presses import DoorPress, press_for


# A door caught a hair from the end would otherwise be called arrived
# before anybody could read the screen saying it was moving.
MIN_TRAVEL_SECONDS = 1.0

# How long past the expected arrival before a close that has not landed
# is called a failure. The bridge's own tolerance rather than a fact
# about any door, which is why the Add form does not ask for it - see
# DOOR_FIELDS. One spelling, here, so a driver honouring a figure that
# IS on file falls back to the same number this class would have used.
DEFAULT_CLOSE_GRACE_SECONDS = 5.0

# DEFAULT_PULSE_SPACING_SECONDS lived here and is gone, along with the
# constructor argument that carried it.
#
# It was one number applied to every door this bridge drives, and it was
# never a fact about a door. The incident behind it - stopped halfway,
# pressed again 1.0s later, the trigger swallowed, then thirteen seconds
# of reported travel over a door that had not moved - was attributed to
# the MSG100 dropping a repeated command, not to the opener's logic
# board. The constant outlived that finding by some months.
#
# What it cost: a Chamberlain opener reached through a dry contact has
# no such window, and the owner met the leftover as a door that refused
# to reverse out of a stop. "Reversing shouldn't be blocked since the
# Chamberlain opener doesn't impose this restriction" - and the bridge
# had no business imposing one on its behalf.
#
# So the window is asked of the device, which is whose it is. See
# DoorDevice.pulse_spacing_seconds, and MerossLanDoorDevice, which is
# the one implementation that returns anything but zero.


class DoorController(GarageDoor):
    def __init__(
        self,
        device: DoorDevice,
        clock: Clock,
        # Identity, defaulted so every existing caller and test keeps
        # working unchanged. A bridge with one door never had to name it,
        # and naming it now would be churn for nothing.
        identifier: str = "garage",
        name: str = "Garage",
        open_seconds: float = 12.0,
        close_seconds: float = 11.0,
        close_grace_seconds: float = DEFAULT_CLOSE_GRACE_SECONDS,
        offline_after_failures: int = 3,
        # Two minutes, not thirty seconds. The offer has to survive
        # somebody reading a warning, deciding, and reaching for the
        # screen - a machine-scale timeout turns a considered second
        # press into a fresh interruption with nothing explaining why.
        confirm_window_seconds: float = 120.0,
        logger: logging.Logger | None = None,
    ) -> None:
        self._device = device
        self._clock = clock
        self._identifier = identifier
        self._name = name
        self._open_seconds = open_seconds
        self._close_seconds = close_seconds
        self._close_grace_seconds = close_grace_seconds
        # What the module was last told, and when.
        self._offline_after_failures = offline_after_failures
        self._confirm_window = confirm_window_seconds
        self._log = logger or logging.getLogger(__name__)

        self._position = DoorPosition.UNKNOWN
        self._direction = Direction.NONE
        self._online = False
        self._sensor_closed = False
        self._failures = 0
        self._close_failed = False
        self._seen_sensor = False
        self._position_since = clock.monotonic()
        # Dead-reckoned distance from shut, 0.0 to 1.0, or None when we
        # have no honest idea. Used for the travel ESTIMATE and nothing
        # else - never for next_action, never for the safety check. See
        # _settle_travelled.
        self._travelled: float | None = None
        self._travel_expected = open_seconds
        self._lock = asyncio.Lock()
        # Set when a press was interrupted. While it holds, the next press
        # goes through whatever it declares - the driver has now been shown
        # the real state and pressed anyway, which is the informed press the
        # interrupt existed to get.
        self._confirm_until = 0.0
        # Set alongside it. Nothing at all is honoured until this passes.
        self._hold_until = 0.0
        # The machine's pause, kept APART from the hold above.
        #
        # They were one field and it cost the owner the one press that
        # must always work. The hold above is a HUMAN pause - a beat to
        # notice the door did something unexpected - and it applies to
        # everything, deliberately. This one is only about not sending a
        # trigger the opener would eat, and it has no business refusing
        # a stop. See press.
        self._spacing_until = 0.0
        # Kept so a press during the hold can be answered with the reason
        # it is being held, rather than a bare refusal. The caller may be
        # a different client from the one that was told the first time.
        self._held_interruption: Interruption | None = None

    # -- identity, the part every device shares ---------------------------
    #
    # `kind` is not here: the family fixes it, so a door cannot be
    # catalogued as anything else. See GarageDoor.kind. Nor is `report` -
    # every garage door answers with a DoorStatus, which is the family's
    # decision and not this class's.

    @property
    def identifier(self) -> str:
        return self._identifier

    @property
    def name(self) -> str:
        return self._name

    async def probe(self) -> ProbeResult:
        """Ask the hardware, which is the only thing that knows.

        Passed straight down rather than answered from what this class
        believes. `online` here is an accumulation - it goes false after
        several failures and stays false until something succeeds - and
        a probe is a fresh question, not a summary of recent history.
        Somebody who has just corrected an address wants to know about
        now, not about the last three minutes.
        """
        return await self._device.probe()

    async def aclose(self) -> None:
        """Let go of whatever hardware this door was holding.

        The controller owns its device, so closing it is its own business
        rather than something the composition root reaches in to do. The
        device is simply asked - not inspected for whether it can be, which
        is a type check wearing a getattr. A device with nothing to release
        says so by inheriting DoorDevice's own answer.
        """
        await self._device.aclose()

    # -- what the car is told ---------------------------------------------

    @property
    def confirm_seconds(self) -> float:
        """How long an interruption's offer stands.

        Published because the screen has to show the offer for exactly as
        long as it is good for. If the app kept its own figure the two
        would drift apart silently, and a press arriving into the gap
        would be met by a second interruption with no account of why.
        """
        return self._confirm_window

    @property
    def status(self) -> DoorStatus:
        press = self._next_press()
        return DoorStatus(
            position=self._position,
            next_action=press.action,
            direction=self._direction,
            online=self._online,
            sensor_closed=self._sensor_closed,
            seconds_in_position=self._clock.monotonic() - self._position_since,
            close_failed=self._close_failed,
            travel_seconds=self._applicable_travel(),
            offers_a_press=press.acts,
        )

    def _next_press(self) -> DoorPress:
        """Everything that follows from the next press, decided once.

        The ONLY place this controller works out what a press means.
        What the door will do, what to believe afterwards, what goes on
        the wire and whether it can achieve anything were once four
        separate derivations here - two of them the same ladder of
        positions written out twice - and nothing obliged them to agree.
        A week went into one of them being wrong.

        Fresh each time rather than cached: it depends on the sensor and
        on what the module was last told, and a stale copy of this
        particular answer is the exact failure it exists to prevent.
        """
        return press_for(
            position=self._position,
            direction=self._direction,
            sensor_closed=self._sensor_closed,
            pulses=self._device.pulses,
        )

    def _applicable_travel(self) -> float:
        """How long the current movement has LEFT, for whoever is watching.

        Callers get one number because they only ever need one: the app
        flashes for the duration of what is happening now, and reads once
        when it should be over.

        It used to be a whole traverse every time, which made a reversal
        look broken. Stop a closing door two seconds in and it only has
        two seconds to climb back, but the screen flashed for twelve and
        the bridge did not admit the door had arrived until eleven
        seconds after it had. An intentional reversal is nearly always an
        "I did not mean that" moments after starting, so the case that
        looked worst was the case that happens most.

        This is the SAME number the bridge judges arrival by - see
        _begin_travel. Reporting a short estimate while still waiting a
        full traverse before believing the door got there would have the
        client read, find it still moving, and read again on the same
        short interval: a polling loop assembled out of two numbers that
        disagreed.
        """
        if self._position.is_moving:
            return self._travel_expected
        if self._position is DoorPosition.CLOSING:
            return self._close_seconds
        return self._open_seconds

    def _settle_travelled(self, now: float) -> None:
        """Bank the distance covered by the movement that is ending.

        Dead reckoning, and worth being honest about: there is one reed
        switch and it only reports fully closed, so this is inference
        from timings of presses the bridge itself issued. The wall button
        and the remote move the door without telling us, and then this is
        measuring something that did not happen.

        That is why it is used for NOTHING but the travel estimate. It
        does not reach next_action, it does not reach the safety check,
        and a press is never refused or allowed on the strength of it.
        The worst a wrong figure can do is flash for the wrong length.
        """
        if self._travelled is None:
            return
        elapsed = now - self._position_since
        if self._position is DoorPosition.OPENING:
            self._travelled = min(1.0, self._travelled + elapsed / self._open_seconds)
        elif self._position is DoorPosition.CLOSING:
            self._travelled = max(0.0, self._travelled - elapsed / self._close_seconds)

    def _begin_travel(self) -> None:
        """How long the movement just started should take."""
        if self._travelled is None or not self._position.is_moving:
            # No usable idea where it is, so promise nothing clever.
            self._travel_expected = self._applicable_full_travel()
            return
        if self._position is DoorPosition.OPENING:
            remaining = (1.0 - self._travelled) * self._open_seconds
        else:
            remaining = self._travelled * self._close_seconds
        # A floor, because a door caught a hair from the end would
        # otherwise be declared arrived before anybody could read it.
        self._travel_expected = max(MIN_TRAVEL_SECONDS, remaining)

    def _applicable_full_travel(self) -> float:
        if self._position is DoorPosition.CLOSING:
            return self._close_seconds
        if self._position is DoorPosition.MOVING:
            return max(self._open_seconds, self._close_seconds)
        return self._open_seconds

    def _move_to(self, position: DoorPosition, direction: Direction | None = None) -> None:
        if direction is not None:
            self._direction = direction
        if position is not self._position:
            now = self._clock.monotonic()
            # Bank the movement that is ending before the clock is reset.
            self._settle_travelled(now)
            self._log.info("door %s -> %s", self._position.value, position.value)
            self._position = position
            self._position_since = now

            # The two positions we ever actually know, pinned. CLOSED is
            # the reed switch; OPEN is the end of a traverse we timed.
            if position is DoorPosition.CLOSED:
                self._travelled = 0.0
            elif position is DoorPosition.OPEN:
                self._travelled = 1.0
            elif position in (
                DoorPosition.UNKNOWN,
                DoorPosition.NOT_CLOSED,
                DoorPosition.MOVING,
            ):
                # Somewhere, and no honest way to say where - a close that
                # never completed, a pulse from an unknown direction, or a
                # door found open with no history. Guessing here is what
                # would make the estimate confidently wrong rather than
                # merely absent.
                self._travelled = None

            self._begin_travel()

    # -- observing ---------------------------------------------------------

    async def refresh(self) -> DoorStatus:
        try:
            reading = await self._device.read()
        except DeviceUnreachable as error:
            self._failures += 1
            if self._failures >= self._offline_after_failures:
                self._online = False
                self._move_to(DoorPosition.UNKNOWN, Direction.NONE)
                self._log.warning("device unreachable (%s)", error)
            return self.status

        self._failures = 0
        self._online = True
        self._sensor_closed = reading.fully_closed

        if reading.fully_closed:
            # The one thing we ever actually know. It just finished going
            # down, so that is the direction to alternate away from.
            self._close_failed = False
            self._seen_sensor = True
            self._move_to(DoorPosition.CLOSED, Direction.DOWN)
            return self.status

        if not self._seen_sensor:
            # First sight of a door that is not closed, with no history to go
            # on. Assume it finished opening - far and away the common case -
            # so the button can offer "Close". The position itself stays the
            # honest "not closed".
            self._seen_sensor = True
            self._move_to(DoorPosition.NOT_CLOSED, Direction.UP)
            return self.status

        elapsed = self._clock.monotonic() - self._position_since

        if self._position is DoorPosition.OPENING:
            # The estimate the caller was handed, not a whole traverse.
            # If these two disagreed, a client reading when it was told
            # to would find the door still moving and read again on the
            # same short interval - a polling loop built out of two
            # numbers nobody obliged to match.
            if elapsed >= self._travel_expected:
                self._move_to(DoorPosition.OPEN, Direction.UP)
            return self.status

        if self._position is DoorPosition.CLOSING:
            if elapsed >= self._travel_expected + self._close_grace_seconds:
                # It was asked to shut and the switch never closed. Either
                # something stopped it or it reversed off an obstruction, and
                # nothing observable tells those apart - so make no promise
                # about which way the next press goes.
                self._close_failed = True
                self._log.warning("close did not complete")
                self._move_to(DoorPosition.NOT_CLOSED, Direction.NONE)
            return self.status

        if self._position is DoorPosition.MOVING:
            # Pulsed from a stationary state whose last direction was
            # unknown (such as close_failed), and the switch is still not
            # closed. Once the traverse has elapsed it has settled open
            # (or bounced back there), so offer Close honestly without
            # claiming a timed OPEN.
            if elapsed >= self._travel_expected:
                self._move_to(DoorPosition.NOT_CLOSED, Direction.UP)
            return self.status

        if self._position in (DoorPosition.CLOSED, DoorPosition.UNKNOWN):
            # Opened by the remote or the wall button while we were not
            # looking. We know it is not closed, and nothing more.
            self._move_to(DoorPosition.NOT_CLOSED, Direction.UP)

        return self.status

    # -- acting ------------------------------------------------------------

    async def press(
        self,
        intent: NextAction | None = None,
        hold_seconds: float = 0.0,
        open_guard_seconds: float = 0.0,
    ) -> PressOutcome:
        """One pulse, unless the door disagrees with what was declared.

        `intent` is what the press is FOR - "open", for a garage button -
        checked against the state the door would have to be in for that to
        make sense. It catches habit: a driver pressing the button on the
        way up the drive while somebody works under a raised door.

        None is the old behaviour and always pulses. The wall button in the
        garage is used by somebody who can see the door, and is never
        checked.

        `hold_seconds` is how long NOTHING may act if this press turns out
        to be interrupted. It arrives with the press rather than living
        here, and that is deliberate on two counts.

        It is the caller's number. The pause is a human decision - a beat
        to notice that the door did something unexpected - made by the
        surface a human is looking at, and a different surface may want a
        different one. Nothing physical governs it.

        And the caller is already counting it. The screen flashes for
        exactly this long. Holding a second copy here would be two numbers
        that must agree with nothing obliging them to, which is how the
        thirty-second confirm window ended up behind a six-second notice.
        Sent with the press, the flash and the lock are the same value by
        construction.

        There is no floor. A caller that asks for nothing gets no hold,
        and that is its own bug to fix - the bridge respects what it was
        told rather than second-guessing it.

        What the bridge does own is that the hold applies to EVERYONE. It
        is a lock on the door, not on a button. Two people in two cars, or
        one person with the app open and a widget on the home screen - a
        pause that only stopped the surface that caused it would leave the
        door open to every other one, and the hazard is a person standing
        underneath, who does not care which phone pressed.

        `open_guard_seconds` is the other pause, and it is nothing to do
        with anybody's attention. A door that has just lifted off the
        floor must not be reversed yet: the opener's deceleration ramp is
        sized for a full travel, so a close beginning a few inches up runs
        out of distance before it runs out of speed and drives the door
        into the concrete.

        It is a STANDING INSTRUCTION, not a prediction - the caller cannot
        know whether its press will start the door from shut, because only
        the sensor read inside this method settles that. So the caller
        states the policy on every press and the bridge applies it in the
        one case it fits: a pulse that went out as OPEN, which by
        construction happens only when the sensor read closed. A door
        already stopped partway is off the floor and has no such problem.

        The two never both apply. One answers an interruption, the other a
        pulse that fired, and a press is only ever one of those.
        """
        async with self._lock:
            await self.refresh()

            if not self._online:
                return PressOutcome(PressResult.OFFLINE, self.status)

            now = self._clock.monotonic()

            # The hold, enforced before anything else is considered.
            #
            # Checked ahead of the disagreement so that it applies no
            # matter what the press declares. A press during the hold is
            # refused on the grounds of the clock alone - re-examining the
            # door first would let a press that happens to agree slip
            # through the pause, and the pause is not about agreement. It
            # is about somebody who cannot see the door being given time
            # after it did something they did not expect.
            #
            # A REFUSED PRESS HAS NO EFFECTS. None at all: it does not
            # move the door, does not set a hold, does not reset one, and
            # its own hold_seconds is discarded unread. Everything else
            # follows from that single rule rather than being a rule of
            # its own - drumming on the button can neither extend the
            # pause nor cut it short, because nothing the refused press
            # asked for happened. Nothing is queued either: a press banked
            # here and honoured at the end is the very reflex the pause
            # exists to break, arriving three seconds late.
            if now < self._hold_until:
                self._log.info("press held: %.1fs left", self._hold_until - now)
                return PressOutcome(
                    PressResult.HELD,
                    self.status,
                    self._held_interruption,
                    seconds_remaining=self._hold_until - now,
                )

            # The spacing, which NEVER refuses a stop, and which most
            # hardware does not ask for at all.
            #
            # It exists so the bridge does not send a trigger the DEVICE
            # would swallow and then believe it landed. That is worth
            # having for a press which STARTS the door: a lost one leaves
            # the bridge describing a travel that never happened.
            #
            # It is not worth having for a press which STOPS one. A door
            # you cannot halt is worse than a label that is briefly
            # wrong, and the owner reports stopping and reversing this
            # door immediately from the wall button. Refusing that press
            # for a second and a half, behind a greyed button, is the
            # bridge inventing a restriction the hardware does not have.
            #
            # The reversal OUT of a stop was the other half of that same
            # sentence and did not get the same treatment - so a door
            # was stopped part way, pressed to close, and refused with
            # 44ms left to run. It needs no special case here: a device
            # with no swallowing window sets no window, so `now` is
            # never inside one. The exemption below is still only about
            # the stop, which must work even on a module that does eat
            # repeats.
            if now < self._spacing_until:
                if self._next_press().action is NextAction.STOP:
                    self._log.info("spacing ignored - a stop is never refused")
                else:
                    left = self._spacing_until - now
                    self._log.info("press spaced: %.1fs left", left)
                    return PressOutcome(
                        PressResult.HELD,
                        self.status,
                        self._held_interruption,
                        seconds_remaining=left,
                    )

            # Nothing to send, so nothing is sent.
            #
            # One case: a door already travelling behind hardware that
            # commands positions rather than pulsing. It is checked
            # before the premise, because what the caller believes is
            # beside the point when no command can reach the opener at
            # all - and ahead of the send, because the alternative is
            # what this replaces. The bridge used to put a command on
            # the wire that the module dropped in silence, and then
            # write "Stopped partway" over a door running to the floor.
            if not self._next_press().acts:
                self._log.info("nothing can reach a %s door", self._position.value)
                return PressOutcome(
                    PressResult.UNREACHABLE_WHILE_MOVING,
                    self.status,
                    seconds_remaining=self._applicable_travel(),
                )

            interruption = self._disagreement(intent)
            if interruption is not None:
                # The caller's number, honoured as given.
                self._hold_until = now + hold_seconds
                self._confirm_until = now + self._confirm_window
                self._held_interruption = interruption
                self._log.info(
                    "press interrupted: %s (holding %.1fs)",
                    interruption.message,
                    hold_seconds,
                )
                return PressOutcome(PressResult.INTERRUPTED, self.status, interruption)

            self._confirm_until = 0.0
            self._hold_until = 0.0
            self._spacing_until = 0.0
            self._held_interruption = None

            # One object per door state, and it carries itself out.
            # What the opener will do, what to believe afterwards and
            # what goes on the wire all come from it - and how MANY
            # commands that takes is its own business. A door on its way
            # down needs two; a shut door must send only one. See
            # presses.py.
            #
            # Note what it is NOT: the caller's intent. That is a
            # different thing entirely and must not be confused with it.
            # See the module docstring.
            press = self._next_press()
            sensor_was_closed = self._sensor_closed
            try:
                await press.send(self._device)
            except DeviceUnreachable as error:
                self._log.warning("press failed: %s", error)
                self._online = False
                self._move_to(DoorPosition.UNKNOWN, Direction.NONE)
                return PressOutcome(PressResult.OFFLINE, self.status)

            self._close_failed = False
            self._apply_expected_effect(press)

            # Two reasons for one mechanism, and the longer wins:
            #
            #   the spacing   this DEVICE swallows a trigger arriving too
            #                 soon after the last, and a pulse the bridge
            #                 assumed landed is worse than one it never
            #                 sent. Usually zero, because usually the
            #                 hardware has no such window - see
            #                 DoorDevice.pulse_spacing_seconds
            #   the guard     a press that lifted the door off the floor
            #                 must not be reversed into the concrete by
            #                 the next one. The caller's number, honoured
            #                 as given
            #
            # With a dry contact on the wire the spacing is zero and only
            # the guard ever sets anything, which is the whole of what
            # this bridge should be imposing on a Chamberlain opener.
            #
            # A door is only lifted off the floor by the press that
            # opens a SHUT one, which is the single-command form and the
            # only press that becomes OPENING from CLOSED.
            self._held_interruption = None
            settle = self._device.pulse_spacing_seconds
            if press.becomes is DoorPosition.OPENING and sensor_was_closed                     and open_guard_seconds > settle:
                settle = open_guard_seconds
                self._log.info("opening - guarded for %.1fs", open_guard_seconds)
            self._spacing_until = now + settle

            self._log.info("pressed -> %s", self._position.value)
            return PressOutcome(PressResult.PRESSED, self.status)

    def _disagreement(self, intent: NextAction | None) -> Interruption | None:
        """Whether this press is for something the door is not ready for.

        The hazard is habit, not staleness. Somebody is working in the
        garage with the door up; a driver arrives and presses the button
        because that is what you do when you get home. The screen may well
        be correct and may well read "Close" - the press is still wrong,
        because the person pressing it wanted the door OPEN and it already
        is. Honouring it brings the door down on whoever is under it.

        So the premise checked is what the press is FOR, not what the app
        happens to be displaying. For a garage door that is "open", and a
        door that is not shut fails it.

        None means go ahead. Three ways to get there:

        No intent declared - the caller is not claiming anything, so there
        is nothing to be wrong about. The wall button in the garage is used
        by someone who can see the door, and is never checked.

        A confirmation is outstanding - the previous press was interrupted,
        the driver was shown the truth, and this is the deliberate second
        press. It is honoured whatever it declares.

        The caller's expectation matches what the next pulse will ACTUALLY
        do. That is the whole check, and it is deliberately the same
        question `next_action` already answers - an earlier version kept a
        separate table of which positions each intent required, which
        disagreed with `next_action` for a door stopped partway and
        rejected presses the caller had offered correctly. One state
        machine, one answer.

        UNKNOWN never matches: if we cannot say what a press does, we
        cannot confirm the caller is right about it.

        There was briefly a second claim here - the position the CALLER
        believed the door to be in - and it was removed as useless. It
        could not catch anything this does not: a door that is not closed
        already fails the open precondition, and a door that IS closed is
        safe to open regardless of what the caller thought. All it could
        ever add was an interrupt on a press that was right.

        State flows one way. The bridge tells callers what the door is;
        callers do not tell the bridge.
        """
        if intent is None:
            return None

        if self._clock.monotonic() < self._confirm_until:
            return None

        expected = self._next_press().action
        if intent is expected and expected is not NextAction.UNKNOWN:
            return None

        return Interruption(
            message=self._disagreement_message(),
            recovery_action=expected,
            sensor_closed=self._sensor_closed,
            confirm_seconds=self._confirm_window,
        )

    def _disagreement_message(self) -> str:
        """What the door is, phrased as the correction it is.

        "Already open" rather than "Open", because the point being made is
        that it is not what you thought.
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
        }[self._position]

    def _apply_expected_effect(self, press: DoorPress) -> None:
        """Believe what that pulse did, to be corrected later by the sensor.

        It applies what the press already decided rather than deciding
        again. This used to walk the same ladder of positions as the
        action prediction did, one function apart - two answers to "what
        does a press do here", with nothing making them agree.
        """
        self._move_to(press.becomes, press.heading)

    # Polling used to live here as run_polling. It moved to the service,
    # which now keeps every device warm through report() rather than
    # doors through refresh() - a loop that calls "tell me about
    # yourself" on a schedule needs to know nothing about what it is
    # calling, so a lock or a camera is polled by the same three lines.
