"""Where a device is, asked fresh each time it is needed.

Its family, and why it is shaped this way, is in
garagebridge.meross.discovery.
"""

from __future__ import annotations

import abc


class HostAddress(abc.ABC):
    """Where the device currently is."""

    @abc.abstractmethod
    def current(self) -> str:
        pass

    @abc.abstractmethod
    async def rediscover(self) -> str | None:
        """Look again. Returns the new address if it changed, else None."""
