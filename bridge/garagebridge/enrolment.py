"""Who is allowed to ask for a token.

Being on the house network is the credential. That is a deliberate choice
and it rests on one fact about this house: guests go on a separate guest
SSID, so nothing but the owner's own devices has ever been on the main one.
Somewhere that is not true, this would be the wrong rule.

Two things it refuses regardless, both structural rather than policy:

*Loopback.* A tunnel - cloudflared, tailscale funnel - connects to the
bridge over 127.0.0.1, so every request arriving from the public internet
looks local. Refusing loopback makes remote enrolment impossible by
construction, with no header to trust and nothing to spoof.

*Anything not private.* If the bridge is ever bound somewhere it should not
be, enrolment does not follow it out.
"""

from __future__ import annotations

import ipaddress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .phrase import EnrolmentPhrase


class EnrolmentPolicy:
    """Two gates, and a device must pass both.

    Being on the house network proves PROXIMITY. The challenge proves
    INTENT. Either alone is weak: guest wifi passwords get handed out and
    then never change, and a secret with no network check is reachable from
    anywhere the bridge is.

    Together they mean a visitor who learns the wifi password still cannot
    quietly enrol a phone that opens the garage from the other side of the
    country, which was the hole in LAN-only.

    The challenge may be left unset, and then only the network check
    applies - correct for somewhere nothing but the owner's devices has
    ever been on the main SSID.
    """

    def __init__(
        self,
        allowed: list[str] | None = None,
        phrase: "EnrolmentPhrase | None" = None,
    ) -> None:
        self._networks = [ipaddress.ip_network(entry, strict=False)
                          for entry in (allowed or [])]
        self._phrase = phrase

    @property
    def wants_challenge(self) -> bool:
        return self._phrase is not None and self._phrase.is_claimed

    def accepts_challenge(self, offered: str | None) -> bool:
        """Whether this request may enrol.

        An UNCLAIMED bridge falls back to the network check alone, which is
        the behaviour that existed before phrases and is correct where
        nothing but the owner's devices has ever been on the main SSID.
        Claiming the bridge is what turns the phrase into a requirement.
        """
        if not self.wants_challenge:
            return True
        return self._phrase.matches(offered)

    def permits(self, client_host: str | None) -> bool:
        if not client_host:
            return False
        try:
            address = ipaddress.ip_address(client_host)
        except ValueError:
            return False

        if address.is_loopback:
            # A tunnel's traffic arrives here. See the module docstring.
            return False

        if self._networks:
            return any(address in network for network in self._networks)

        return address.is_private

    def describe(self) -> str:
        if not self._networks:
            return "any private address except loopback"
        return ", ".join(str(n) for n in self._networks)
