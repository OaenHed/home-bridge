"""One observation from the door's contact sensor.

Its family, and why it is shaped this way, is in garagebridge.device.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SensorReading:
    """One observation from the door's contact sensor.

    `fully_closed` is the only thing the hardware actually knows. A sensor
    that is not fully_closed means open OR mid-travel - it cannot tell them
    apart, which is why opening has to be timed rather than sensed.
    """

    fully_closed: bool
