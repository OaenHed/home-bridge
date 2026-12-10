"""An address the bridge re-finds when DHCP moves the device.

Its family, and why it is shaped this way, is in
garagebridge.meross.discovery.
"""

from __future__ import annotations

import asyncio
import logging
import socket

from .host_address import HostAddress
from .neighbour_table import NeighbourTable, normalise


async def provoke_arp(like_host: str) -> None:
    """UDP to a dead port on every address in that /24, to fill the cache.

    Module-level because two things want it: one device chasing its own
    MAC after a lease change, and the Add dialog asking what is out there
    at all. Nothing is sent but an empty datagram to the discard port, so
    this neither expects nor waits for an answer - the point is purely
    that the kernel must ARP for each address to send it, and the replies
    land in the neighbour table.
    """
    prefix = like_host.rsplit(".", 1)[0]
    targets = [f"{prefix}.{n}" for n in range(1, 255)]

    loop = asyncio.get_running_loop()
    await asyncio.gather(
        *(loop.run_in_executor(None, _poke, address) for address in targets),
        return_exceptions=True,
    )
    # The replies need a moment to arrive and be recorded.
    await asyncio.sleep(1.5)


def _poke(address: str) -> None:
    """One empty datagram at the discard port. Nothing listens; the ARP
    the kernel must send first is the entire point."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    probe.settimeout(0.05)
    try:
        probe.sendto(b"", (address, 9))
    except OSError:
        pass
    finally:
        probe.close()


class MacTrackedHost(HostAddress):
    """Follows one MAC address around the subnet."""

    def __init__(
        self,
        host: str,
        mac: str,
        neighbours: NeighbourTable | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._host = host
        self._mac = normalise(mac)
        self._neighbours = neighbours or NeighbourTable()
        self._log = logger or logging.getLogger(__name__)

    def current(self) -> str:
        return self._host

    async def rediscover(self) -> str | None:
        found = self._neighbours.lookup(self._mac)
        if found is None:
            # Not in the cache - make the kernel go and ask.
            await self._provoke_arp()
            found = self._neighbours.lookup(self._mac)

        if found is None:
            self._log.warning("%s is not on the network", self._mac)
            return None
        if found == self._host:
            return None

        self._log.warning("device moved: %s -> %s", self._host, found)
        self._host = found
        return found

    async def _provoke_arp(self) -> None:
        await provoke_arp(self._host)
