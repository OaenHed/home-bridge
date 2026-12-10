"""The time, injected so timing can be tested without sleeping.

Its family, and why it is shaped this way, is in garagebridge.device.
"""

from __future__ import annotations

import abc


class Clock(abc.ABC):
    """Injected so the controller's timing can be tested without sleeping."""

    @abc.abstractmethod
    def monotonic(self) -> float:
        pass
