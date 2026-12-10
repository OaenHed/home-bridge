"""The addresses this bridge knows itself by.

Handed to a client when it enrols, so that nobody ever types a remote
address and nobody can therefore get one wrong. The client stores the pair
and tries them in order; which one works depends on where the client is,
and that is the client's business to discover, not ours to predict.

Two addresses, and they are NOT interchangeable:

    lan      - always known, and known to WORK, because it is the address
               the enrolling request actually arrived over. Nothing is
               detected or guessed; a request got here through it.
    external - the route from outside, which exists only if someone
               configured the forward and the IP could just be confirmed.
               Omitted entirely when either is missing.

Why external is omitted rather than guessed or remembered: a client told an
address that does not work spends a connection attempt discovering that,
from wherever it happens to be, and a garage door is the wrong place to
learn patience. No entry at all leaves the client with whatever it already
had, which is strictly better than a confident wrong answer.

This is also the reason enrolment BLOCKS on a fresh external check. The
whole value of the answer is that it was true a moment ago. See
external_address.py.
"""

from __future__ import annotations

import logging

from .external_address import ExternalAddress

LOGGER = logging.getLogger(__name__)


class BridgeAddresses:
    """Composes the address list handed over at enrolment.

    Owns the POLICY - what belongs in the list, what gets left out, and
    that the external entry is never stale. The one fact it cannot know
    itself, the address a particular request came in over, is handed to it
    per call.
    """

    def __init__(
        self,
        external: ExternalAddress,
        logger: logging.Logger | None = None,
    ) -> None:
        self._external = external
        self._log = logger or LOGGER

    async def as_json(self, lan: str) -> dict:
        """The pair, as the enrol response carries it.

        [lan] is the base address this request arrived over - scheme, host
        and port, no trailing slash. Blocks on confirming the external
        address, because an enrolment is exactly the moment the answer has
        to be current.
        """
        addresses: dict[str, str] = {"lan": lan}

        port = self._external.port
        if port is None:
            # Nobody has configured a forward, so there is no remote route
            # to hand over. Not a fault: a bridge used only from the house
            # is a perfectly good bridge.
            self._log.info("no external port configured - LAN address only")
            return addresses

        ip = await self._external.refresh()
        if ip is None:
            # Could not confirm it right now. The client keeps whatever it
            # already had rather than being handed something unproven.
            self._log.warning("external address unconfirmed - LAN address only")
            return addresses

        addresses["external"] = f"http://{ip}:{port}"
        return addresses
