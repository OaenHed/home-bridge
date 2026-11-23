"""Bearer-token authentication, one token per device.

The header still looks the same to callers - `Authorization: Bearer <x>` -
but the token is now matched against enrolled devices rather than a single
shared secret, so the caller can be named in a log and withdrawn on its own.
"""

from __future__ import annotations

from .tokens import DeviceToken, TokenStore


class TokenAuthenticator:
    def __init__(self, store: TokenStore) -> None:
        self._store = store

    def device_for(self, authorization_header: str | None) -> DeviceToken | None:
        """Which enrolled device presented this header, if any.

        Returns the device rather than a bool so callers can say WHO opened
        the door. A shared secret could never answer that.
        """
        token = self._presented(authorization_header)
        if token is None:
            return None
        device = self._store.find(token)
        if device is not None:
            self._store.mark_used(device)
        return device

    def is_valid(self, authorization_header: str | None) -> bool:
        return self.device_for(authorization_header) is not None

    @staticmethod
    def _presented(authorization_header: str | None) -> str | None:
        if not authorization_header:
            return None
        scheme, _, presented = authorization_header.partition(" ")
        if scheme.lower() != "bearer":
            return None
        token = presented.strip()
        return token or None
