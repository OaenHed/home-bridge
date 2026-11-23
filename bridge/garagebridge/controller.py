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
"""

from __future__ import annotations

import asyncio
import enum
import logging
from dataclasses import dataclass

from .device import Clock, DeviceUnreachable, DoorDevice
from .doorstate import Direction, DoorPosition, DoorStatus, Interruption, NextAction


class PressResult(enum.Enum):
    PRESSED = "pressed"
    OFFLINE = "offline"
    # The press declared an intent the door disagreed with. Nothing was
    # pulsed. Pressing again goes through - see Interruption.
    INTERRUPTED = "interrupted"


@dataclass(frozen=True)
class PressOutcome:
    result: PressResult
    status: DoorStatus
    interruption: Interruption | None = None

    @property
    def http_status(self) -> int:
        if self.result is PressResult.OFFLINE:
            return 503
        if self.result is PressResult.INTERRUPTED:
            # Not an error: the request was understood and deliberately not
            # performed. 409 says the state conflicts with the premise.
            return 409
        return 202

    def as_json(self) -> dict:
        body = {"result": self.result.value, "door": self.status.as_json()}
        if self.interruption is not None:
            body["interrupt"] = self.interruption.as_json()
        return body


class DoorController:
    def __init__(
        self,
        device: DoorDevice,
        clock: Clock,
        open_seconds: float = 12.0,
        close_seconds: float = 11.0,
        close_grace_seconds: float = 5.0,
        offline_after_failures: int = 3,
        confirm_window_seconds: float = 30.0,
        logger: logging.Logger | None = None,
    ) -> None:
        self._device = device
        self._clock = clock
        self._open_seconds = open_seconds
        self._close_seconds = close_seconds
        self._close_grace_seconds = close_grace_seconds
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
        self._lock = asyncio.Lock()
        # Set when a press was interrupted. While it holds, the next press
        # goes through whatever it declares - the driver has now been shown
        # the real state and pressed anyway, which is the informed press the
        # interrupt existed to get.
        self._confirm_until = 0.0

    # -- what the car is told ---------------------------------------------

    @property
    def status(self) -> DoorStatus:
        return DoorStatus(
            position=self._position,
            next_action=self._predict_next_action(),
            direction=self._direction,
            online=self._online,
            sensor_closed=self._sensor_closed,
            seconds_in_position=self._clock.monotonic() - self._position_since,
            close_failed=self._close_failed,
            travel_seconds=self._applicable_travel(),
        )

    def _applicable_travel(self) -> float:
        """How long the CURRENT movement takes, for whoever is watching.

        Callers get one number because they only ever need one: the app
        flashes for the duration of what is happening now, and reads once
        when it should be over. Which of the two that is depends on which
        way the door is going.
        """
        if self._position is DoorPosition.CLOSING:
            return self._close_seconds
        return self._open_seconds

    def _predict_next_action(self) -> NextAction:
        """What the opener will do with the next pulse.

        It alternates: from rest it travels opposite to last time, and while
        moving it stops. Where we genuinely do not know which way it went
        last, we say so rather than promise.
        """
        if self._position is DoorPosition.CLOSED:
            return NextAction.OPEN
        if self._position.is_moving:
            return NextAction.STOP
        if self._position is DoorPosition.OPEN:
            return NextAction.CLOSE
        if self._position in (DoorPosition.STOPPED, DoorPosition.NOT_CLOSED):
            if self._direction is Direction.UP:
                return NextAction.CLOSE
            if self._direction is Direction.DOWN:
                return NextAction.OPEN
        return NextAction.UNKNOWN

    def _move_to(self, position: DoorPosition, direction: Direction | None = None) -> None:
        if direction is not None:
            self._direction = direction
        if position is not self._position:
            self._log.info("door %s -> %s", self._position.value, position.value)
            self._position = position
            self._position_since = self._clock.monotonic()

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
            if elapsed >= self._open_seconds:
                self._move_to(DoorPosition.OPEN, Direction.UP)
            return self.status

        if self._position is DoorPosition.CLOSING:
            if elapsed >= self._close_seconds + self._close_grace_seconds:
                # It was asked to shut and the switch never closed. Either
                # something stopped it or it reversed off an obstruction, and
                # nothing observable tells those apart - so make no promise
                # about which way the next press goes.
                self._close_failed = True
                self._log.warning("close did not complete")
                self._move_to(DoorPosition.NOT_CLOSED, Direction.NONE)
            return self.status

        if self._position in (DoorPosition.CLOSED, DoorPosition.UNKNOWN):
            # Opened by the remote or the wall button while we were not
            # looking. We know it is not closed, and nothing more.
            self._move_to(DoorPosition.NOT_CLOSED, Direction.UP)

        return self.status

    # -- acting ------------------------------------------------------------

    async def press(self, intent: NextAction | None = None) -> PressOutcome:
        """One pulse, unless the door disagrees with what was declared.

        `intent` is what the press is FOR - "open", for a garage button -
        checked against the state the door would have to be in for that to
        make sense. It catches habit: a driver pressing the button on the
        way up the drive while somebody works under a raised door.

        None is the old behaviour and always pulses. The wall button in the
        garage is used by somebody who can see the door, and is never
        checked.
        """
        async with self._lock:
            await self.refresh()

            if not self._online:
                return PressOutcome(PressResult.OFFLINE, self.status)

            interruption = self._disagreement(intent)
            if interruption is not None:
                self._confirm_until = self._clock.monotonic() + self._confirm_window
                self._log.info("press interrupted: %s", interruption.message)
                return PressOutcome(PressResult.INTERRUPTED, self.status, interruption)

            self._confirm_until = 0.0

            # The value the MSG100 will actually act on - NOT the caller's
            # intent, which is a different thing entirely and must not be
            # confused with it. See the module docstring.
            #
            # This ALWAYS contradicts the sensor, deliberately and every
            # time. It is how a device with a position API is made to
            # behave like a button.
            relay_target = DoorPosition.OPEN if self._sensor_closed else DoorPosition.CLOSED
            try:
                await self._device.request(relay_target)
            except DeviceUnreachable as error:
                self._log.warning("press failed: %s", error)
                self._online = False
                self._move_to(DoorPosition.UNKNOWN, Direction.NONE)
                return PressOutcome(PressResult.OFFLINE, self.status)

            self._close_failed = False
            self._apply_expected_effect()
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

        expected = self._predict_next_action()
        if intent is expected and expected is not NextAction.UNKNOWN:
            return None

        return Interruption(
            message=self._disagreement_message(),
            recovery_action=expected,
            sensor_closed=self._sensor_closed,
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
            DoorPosition.STOPPED: "Stopped partway",
            DoorPosition.NOT_CLOSED: "Already open",
            DoorPosition.UNKNOWN: "Position unknown",
        }[self._position]

    def _apply_expected_effect(self) -> None:
        """Predict what that pulse did, to be corrected later by the sensor."""
        position = self._position

        if position is DoorPosition.CLOSED:
            self._move_to(DoorPosition.OPENING, Direction.UP)
            return

        if position.is_moving:
            # Stops dead partway. The direction is deliberately kept, because
            # the next press alternates off the direction it was travelling.
            self._move_to(DoorPosition.STOPPED)
            return

        if position is DoorPosition.OPEN:
            self._move_to(DoorPosition.CLOSING, Direction.DOWN)
            return

        if position in (DoorPosition.STOPPED, DoorPosition.NOT_CLOSED):
            if self._direction is Direction.UP:
                self._move_to(DoorPosition.CLOSING, Direction.DOWN)
                return
            if self._direction is Direction.DOWN:
                self._move_to(DoorPosition.OPENING, Direction.UP)
                return

        # No idea which way it went. Say so; the sensor may rescue us.
        self._move_to(DoorPosition.UNKNOWN, Direction.NONE)

    async def run_polling(self, interval_seconds: float) -> None:
        """Keep `status` warm so the car gets an instant answer."""
        while True:
            try:
                await self.refresh()
            except Exception:
                self._log.exception("poll failed")
            await asyncio.sleep(interval_seconds)
