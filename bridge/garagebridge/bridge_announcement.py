"""Saying where this bridge is, so that nobody has to type it.

The first contact between a client and this bridge has always been a
person reading an IP address off a Pi and typing it into a car. That is
the one step in the whole system with no way to check itself: a typo
produces "can't reach the garage", which looks exactly like a bridge that
is down, and the person who made the typo is the person trying to
diagnose it.

So the bridge announces itself on the LAN over mDNS, under
`_garagebridge._tcp`, and the client's settings screen offers what it
finds. Same shape as the admin page's device search: ask the network,
show what answered, let somebody pick - rather than ask a person for a
fact the network already knows.

**What is NOT in the advertisement.** No token, no phrase, nothing a
listener could use. An mDNS record is broadcast to every device on the
segment and cached by anything that feels like it, so it carries exactly
what a client needs to START the conversation - a host, a port, a name to
show in a list - and the conversation itself is still over HTTP with a
credential. Discovery is not authentication and this is not a way in:
enrolment still requires being on the house network AND holding the
phrase.

**It is advertised, never required.** A client that was told an address
by hand never asks. A bridge whose network stack refuses to register -
multicast filtered by an access point, an interface that is not up yet -
logs that and carries on serving, because an advert is a convenience and
the bridge is not.

**Nothing is advertised from loopback.** A bridge bound to 127.0.0.1 is
not reachable by anything that could hear the advert, and publishing a
record nobody can use is worse than publishing none: it puts an address
in somebody's list that fails the moment they pick it. Same rule, and the
same reason, as AdminPage refusing to print a URL in that case.
"""

from __future__ import annotations

import logging
import socket

from .admin_page import WILDCARDS, detect_lan_address

LOGGER = logging.getLogger(__name__)

# The name clients look for. Ours, under the convention for a service
# nobody has registered with IANA: one word, lowercase, unlikely to
# collide with anything else on a home network.
SERVICE_TYPE = "_garagebridge._tcp.local."


class BridgeAnnouncement:
    """This bridge, as the LAN hears about it.

    Takes the bind address rather than finding one itself, because what
    is published has to be what is LISTENING - a bridge bound to one
    interface and advertised on another is a list entry that times out.

    The zeroconf import is deliberately deferred to [start]. A bridge
    whose deploy has not installed it yet still serves doors, which is
    the whole order of importance here, and the missing dependency is
    reported as one line rather than as a service that will not boot.
    """

    def __init__(
        self,
        host: str,
        port: int,
        name: str | None = None,
        detect=detect_lan_address,
    ) -> None:
        self._host = host
        self._port = port
        self._name = name or socket.gethostname()
        self._detect = detect
        self._zeroconf = None
        self._info = None

    @property
    def address(self) -> str | None:
        """The address to publish, or None if there is nothing honest to say.

        Three answers, the same three AdminPage gives and for the same
        reasons: a named bind is published as given, a wildcard is
        detected, and loopback publishes nothing at all.
        """
        if self._host in WILDCARDS:
            return self._detect()
        try:
            import ipaddress

            if ipaddress.ip_address(self._host).is_loopback:
                return None
        except ValueError:
            # A host NAME rather than an address. "localhost" is the one
            # spelling of loopback anybody actually writes, so it is
            # worth catching by hand; anything else is published as given
            # and either resolves for the client or does not.
            if self._host.lower().startswith("localhost"):
                return None
        return self._host

    @property
    def service_name(self) -> str:
        """What a client shows in its list. The host's own name.

        A person with two bridges knows which Pi is which; a person with
        one never reads it. Either way it beats an IP address, which is
        the thing this whole module exists to stop people reading.
        """
        return f"{self._name}.{SERVICE_TYPE}"

    async def start(self) -> bool:
        """Begin answering. False if it could not, with the reason logged.

        Never raises. An advert is a convenience - a bridge that refused
        to start because a multicast socket would not bind would be
        trading the thing that matters for the thing that does not.
        """
        address = self.address
        if address is None:
            LOGGER.info(
                "not announcing on the LAN: bound to %s, which nothing on "
                "the network could reach",
                self._host,
            )
            return False
        try:
            from zeroconf import IPVersion, ServiceInfo
            from zeroconf.asyncio import AsyncZeroconf
        except ImportError:
            LOGGER.warning(
                "not announcing on the LAN: zeroconf is not installed. "
                "Clients can still be given the address by hand"
            )
            return False

        try:
            self._info = ServiceInfo(
                SERVICE_TYPE,
                self.service_name,
                addresses=[socket.inet_aton(address)],
                port=self._port,
                # Enough for a client to build a base URL and show a row
                # in a list. Nothing here is a secret and nothing here is
                # trusted: see the module note.
                properties={"name": self._name, "api": "/api"},
                server=f"{self._name}.local.",
            )
            # Told which interface, rather than left to go and find
            # out. We already know the one we are bound to - it is the
            # address in the record - and enumerating interfaces is both
            # unnecessary here and the thing that fails inside a
            # sandboxed unit (see garagebridge.service, AF_NETLINK).
            #
            # V4Only for the same reason it publishes an A record: the
            # bridge is reached over IPv4, and asking for a v6 socket on
            # a host that has none is an error about the wrong thing.
            self._zeroconf = AsyncZeroconf(
                interfaces=[address], ip_version=IPVersion.V4Only
            )
            await self._zeroconf.async_register_service(self._info)
        except Exception as error:
            # Deliberately broad. Multicast gets filtered by access
            # points, interfaces come up late, and none of that is worth
            # failing to open a garage door over.
            LOGGER.warning("could not announce on the LAN: %r", error)
            await self.aclose()
            return False

        LOGGER.info(
            "announcing as %s on %s:%s", self.service_name, address, self._port
        )
        return True

    async def aclose(self) -> None:
        """Withdraw the advert. Safe to call when nothing was registered.

        Worth doing properly rather than letting the record expire: a
        stale entry in somebody's list points at a bridge that is no
        longer there, and they would pick it.
        """
        zeroconf = self._zeroconf
        self._zeroconf = None
        if zeroconf is None:
            return
        try:
            if self._info is not None:
                await zeroconf.async_unregister_service(self._info)
            await zeroconf.async_close()
        except Exception as error:
            LOGGER.debug("announcement did not close cleanly: %r", error)
        finally:
            self._info = None
