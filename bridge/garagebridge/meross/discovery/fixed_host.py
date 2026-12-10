"""An address somebody pinned, and that is the end of it.

Its family, and why it is shaped this way, is in
garagebridge.meross.discovery.
"""

from __future__ import annotations

from .host_address import HostAddress


class FixedHost(HostAddress):
    """The address from the config, and nothing cleverer."""

    def __init__(self, host: str) -> None:
        self._host = host

    def current(self) -> str:
        return self._host

    async def rediscover(self) -> str | None:
        return None
