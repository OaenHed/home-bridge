"""The real clock.

Its family, and why it is shaped this way, is in garagebridge.device.
"""

from __future__ import annotations

import time
from .clock import Clock


class SystemClock(Clock):
    def monotonic(self) -> float:
        return time.monotonic()
