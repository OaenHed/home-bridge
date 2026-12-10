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

from .fixed_host import FixedHost
from .host_address import HostAddress
from .mac_tracked_host import MacTrackedHost, provoke_arp
from .neighbour_table import ARP_TABLE, NeighbourTable

__all__ = [
    "ARP_TABLE",
    "FixedHost",
    "HostAddress",
    "MacTrackedHost",
    "NeighbourTable",
    "provoke_arp",
]
