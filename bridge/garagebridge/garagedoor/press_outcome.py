"""Everything that happened, and the door it left behind.

Its family, and why it is shaped this way, is in garagebridge.garagedoor.
"""

from __future__ import annotations

from dataclasses import dataclass
from .press_result import PressResult
from ..doorstate import DoorStatus, Interruption


@dataclass(frozen=True)
class PressOutcome:
    """Everything that happened, and the door it left behind.

    One value, built complete, carrying the status with it - so a caller
    never has to read the door again to find out what its own press did,
    and the result and the state it is describing cannot be a request
    apart.

    Family vocabulary rather than one implementation's: this is the shape
    of the answer, and the HTTP code it maps to, for any garage door.
    """

    result: PressResult
    status: DoorStatus
    interruption: Interruption | None = None
    # Seconds left on the hold, for a HELD outcome. The client shows this
    # rather than counting down a copy of its own - the hold is the
    # bridge's rule, so the bridge is the only thing entitled to say when
    # it ends.
    seconds_remaining: float = 0.0

    @property
    def http_status(self) -> int:
        if self.result is PressResult.OFFLINE:
            return 503
        if self.result is PressResult.INTERRUPTED:
            # Not an error: the request was understood and deliberately not
            # performed. 409 says the state conflicts with the premise.
            return 409
        if self.result is PressResult.UNREACHABLE_WHILE_MOVING:
            # 409 like an interruption: understood, and deliberately not
            # performed because the door's state is incompatible with
            # it. Not 429 - waiting changes nothing except that the door
            # arrives.
            return 409
        if self.result is PressResult.HELD:
            # 429 rather than another 409: the premise has not changed
            # since the 409 that preceded it, only the clock has. "Too
            # many requests" is exactly what this is, and Retry-After is
            # the standard way to say how long - see seconds_remaining.
            return 429
        return 202

    def as_json(self) -> dict:
        body = {"result": self.result.value, "door": self.status.as_json()}
        if self.interruption is not None:
            body["interrupt"] = self.interruption.as_json()
        if self.result is PressResult.HELD:
            body["secondsRemaining"] = round(self.seconds_remaining, 2)
        return body
