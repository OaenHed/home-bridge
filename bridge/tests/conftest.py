from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from garagebridge.device import Clock  # noqa: E402


# A beat between two presses in a test that is not about timing.
#
# These advances used to be spelled DEFAULT_PULSE_SPACING_SECONDS,
# imported from DoorController, back when the controller refused any
# press inside that window whatever hardware was on the wire. It no
# longer does - the window belongs to the device, and is zero for
# everything but an MSG100 - so importing a controller constant here
# would be asserting a rule that is gone.
#
# They are kept rather than deleted because the advance does a second
# job: a simulated door TRAVELS while the clock moves, and several of
# these tests depend on where it got to. Shortening them would change
# what they exercise.
#
# A test that is genuinely about a swallowing module states that figure
# itself - see meross.PULSE_SPACING_SECONDS and test_spacing.py.
BETWEEN_PRESSES = 1.5


class FakeClock(Clock):
    """A clock the tests drive by hand, so no test ever sleeps."""

    def __init__(self, start: float = 1000.0) -> None:
        self._now = start

    def monotonic(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds
