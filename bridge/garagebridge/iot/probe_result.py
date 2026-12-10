"""Whether a piece of hardware is there, asked now.

Its family, and why it is shaped this way, is in garagebridge.iot.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProbeResult:
    """Whether the thing a device drives is actually there, asked just now.

    Two parts, and both are needed. `reachable` is what a screen draws.
    `detail` is what somebody fixes the problem with - the address that
    did not answer, the channel that is not on the device, the fact that
    there was nothing to look for because it is a simulation. A bare
    false tells you to go and read a log, which is where this question
    gets asked instead of.

    Deliberately not a door's answer, a lock's answer or a camera's. It
    says nothing about what the device IS or what state it is in - only
    whether the bridge can currently talk to whatever it is wired to.
    """

    reachable: bool
    detail: str = ""

    def as_json(self) -> dict:
        return {"reachable": self.reachable, "detail": self.detail}
