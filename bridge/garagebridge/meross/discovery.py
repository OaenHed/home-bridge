"""Finding the door opener when its address moves.

An IP address in a config file is a promise the network never made. A DHCP
lease expires, a router reboots, a device re-associates, and the address
quietly becomes someone else's - at which point the bridge is talking to a
printer. Pinning it with a DHCP reservation moves the problem into router
configuration, which is one more place to get it wrong.

The MAC address does not move. So the bridge keeps the last address it knew
and, whenever that stops answering, goes looking for the MAC again.

Rediscovery is deliberately cheap and needs no root: sending a UDP datagram
to a dead port forces the kernel to ARP for that address, and the answers
land in the neighbour table where they can be read. No ping, no raw sockets,
no external tools.
"""

from __future__ import annotations

import abc
import asyncio
import logging
import socket
from pathlib import Path

ARP_TABLE = Path("/proc/net/arp")


def _normalise(mac: str) -> str:
    return mac.lower().replace("-", ":").strip()


class NeighbourTable:
    """The kernel's ARP cache, as a MAC -> IP lookup.

    Injected rather than called directly so the behaviour above it can be
    tested on a machine that has no /proc.
    """

    def __init__(self, source: Path = ARP_TABLE) -> None:
        self._source = source

    def lookup(self, mac: str) -> str | None:
        wanted = _normalise(mac)
        for ip, found in self.entries():
            if found == wanted:
                return ip
        return None

    def entries(self) -> list[tuple[str, str]]:
        try:
            lines = self._source.read_text().splitlines()[1:]
        except OSError:
            return []

        found: list[tuple[str, str]] = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 4 and parts[3] != "00:00:00:00:00:00":
                found.append((parts[0], _normalise(parts[3])))
        return found


class HostAddress(abc.ABC):
    """Where the device currently is."""

    @abc.abstractmethod
    def current(self) -> str:
        pass

    @abc.abstractmethod
    async def rediscover(self) -> str | None:
        """Look again. Returns the new address if it changed, else None."""


class FixedHost(HostAddress):
    """The address from the config, and nothing cleverer."""

    def __init__(self, host: str) -> None:
        self._host = host

    def current(self) -> str:
        return self._host

    async def rediscover(self) -> str | None:
        return None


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
        self._mac = _normalise(mac)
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
