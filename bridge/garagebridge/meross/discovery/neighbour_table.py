"""The machine's own ARP table, read rather than guessed at.

Its family, and why it is shaped this way, is in
garagebridge.meross.discovery.
"""

from __future__ import annotations

from pathlib import Path


ARP_TABLE = Path("/proc/net/arp")


def normalise(mac: str) -> str:
    return mac.lower().replace("-", ":").strip()


class NeighbourTable:
    """The kernel's ARP cache, as a MAC -> IP lookup.

    Injected rather than called directly so the behaviour above it can be
    tested on a machine that has no /proc.
    """

    def __init__(self, source: Path = ARP_TABLE) -> None:
        self._source = source

    def lookup(self, mac: str) -> str | None:
        wanted = normalise(mac)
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
                found.append((parts[0], normalise(parts[3])))
        return found
