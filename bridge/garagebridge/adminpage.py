"""Where a person on the house network finds the admin page.

**A guess, and the only one in this bridge.** Everything handed to a CLIENT
is proven: BridgeAddresses gives out the address a request actually arrived
over, precisely so that nobody is ever told an address that does not work.
This is different in kind. It goes in the journal for somebody who has just
deployed and wants to open the page, and being approximately right there
costs nothing - they can see whether it loads. It is never handed to a
client and never stored.

Why it has to be guessed at all: the bridge binds `0.0.0.0`, which is not
an address anybody can type into a browser, and at startup no request has
arrived to learn a real one from.

**What it refuses to guess.** A bridge bound to loopback is not reachable
from the LAN, and /admin would refuse the connection even from there - see
EnrolmentPolicy, which treats loopback as a tunnel on purpose. So it says
so, rather than printing a URL that cannot work. A line in a log that sends
somebody to a dead address wastes more time than no line at all.
"""

from __future__ import annotations

import ipaddress
import logging
import socket

LOGGER = logging.getLogger(__name__)

# Where the page lives, in one place. api.py declares its route with this
# and check-config quotes it, so the path somebody is told to open and the
# path that answers cannot drift apart.
#
# It lives HERE rather than in api.py because check-config has to be able
# to print it, and check-config deliberately imports nothing heavier than
# the standard library - it is what a deploy asks before restarting, so it
# must work on a machine where fastapi is not installed yet.
ADMIN_PATH = "/admin"

# Addresses that mean "every interface" rather than naming one.
WILDCARDS = ("0.0.0.0", "::", "*", "")


def detect_lan_address() -> str | None:
    """This host's address on its way out, or None if it cannot be told.

    Asks the kernel which local address it would use to reach somewhere
    else. No packet is sent - connecting a UDP socket only fixes its peer -
    so nothing is contacted, nothing can time out, and the answer is
    immediate.

    The peer is in 192.0.2.0/24, TEST-NET-1, which is reserved for
    documentation and routed nowhere. It cannot resolve to a real host
    however long this code lives.

    Only a PRIVATE address is returned. A bridge that printed a public one
    would be putting the house's external address into the journal, for a
    page that is refused from outside in any case.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        found = probe.getsockname()[0]
    except OSError as error:
        # No route at all - a Pi whose network is not up yet. Saying so is
        # the honest answer; inventing an address is not.
        LOGGER.debug("could not detect a LAN address (%s)", error)
        return None
    finally:
        probe.close()

    try:
        address = ipaddress.ip_address(found)
    except ValueError:
        return None
    if address.is_loopback or not address.is_private:
        return None
    return found


class AdminPage:
    """The page's own answer to "where would I be opened from".

    Given the bind host and port rather than reading config, so that the
    one place that decides where the bridge listens is also the one place
    that decides what to say about it.
    """

    def __init__(
        self,
        bind_host: str,
        port: int,
        path: str,
        detect=detect_lan_address,
    ) -> None:
        self._bind_host = bind_host
        self._port = port
        self._path = path
        # Injected so a test can say what the network looks like. Nothing
        # else ever passes it.
        self._detect = detect

    def describe(self) -> str:
        """The URL, or why there is not one, phrased for whoever deployed.

        Three honest answers rather than one hopeful one: the URL, the
        reason there is no URL, or the port alone when this host cannot
        tell what it is called on the LAN.

        No label on the front. The journal writes "admin page: %s" and the
        deploy banner puts it in an aligned column; the wording of the
        answer is this object's business and where it sits on the screen
        is the caller's.
        """
        if self._bind_host not in WILDCARDS:
            # A named address: it is what somebody asked us to listen on,
            # so it is what they should type - unless it is loopback, which
            # no browser on the LAN can reach and /admin refuses anyway.
            if self._is_loopback(self._bind_host):
                return (
                    f"unreachable - bound to {self._bind_host}, which is "
                    "loopback, and /admin refuses loopback. Set bind_host "
                    "to 0.0.0.0 to use it from the house network"
                )
            return self._url(self._bind_host)

        found = self._detect()
        if found is None:
            return (
                f"port {self._port}, path {self._path} - could not detect "
                "this host's LAN address, so use whatever address you "
                "reach it on"
            )
        return self._url(found)

    def _url(self, host: str) -> str:
        return f"http://{host}:{self._port}{self._path}"

    def _is_loopback(self, host: str) -> bool:
        """A host name that is not an address is taken at its word.

        "localhost" is the one everybody writes, so it is recognised; any
        other name we cannot resolve is assumed to be a real one somebody
        meant.
        """
        if host == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False
