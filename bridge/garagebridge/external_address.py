"""Where this bridge believes it can be reached from outside the house.

The port is a person's decision, made once - it is configured, not
detected, and does not change on its own. The IP is the opposite: nobody
chooses it, it is whatever the ISP currently hands out, and the only way to
know it is to ask. Since 2026-11-26 we know this house is NOT behind
CGNAT - Bell's own WAN address matches what the outside world sees exactly
- so asking a public echo service is a reliable answer here, not a guess.

Refreshed at exactly three moments, and never on a clock:

    startup        - kicked off in the background. Must not delay the
                     bridge becoming locally operable; the garage door
                     does not care what the internet thinks.
    a lease request - BLOCKS, because the entire point of that answer is
                     "is this still true", and a cached guess defeats it.
    "check now"    - the admin page asking on demand. Also blocks.

All three share one in-flight check - a lease request landing while
startup's own check is still running waits on that SAME attempt rather
than starting a second one, since the answer is one fact about the
bridge, not something that varies by who is asking.

A failed check never touches what was last confirmed - the owner can still
see the old value and when it was good for on the admin page - but
`refresh()` itself returns None on failure, distinctly from a stale
success, because a lease response must never hand out an address it did
not just verify. See the module docstring in api.py's admin section for
why: an address that is wrong is worse than no address, since a client
asked to trust it will spend a connection attempt finding out the hard
way, from wherever it happens to be.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

import httpx

LOGGER = logging.getLogger(__name__)

DEFAULT_ECHO_URL = "https://api.ipify.org"

# Bounded so a lease request - which BLOCKS on this - can never hang on a
# dependency that has nothing to do with operating the door.
CHECK_TIMEOUT_SECONDS = 4.0


class ExternalAddress:
    """The bridge's own external IP and port, as far as it currently knows.

    The port is loaded once from [store_path] and persists until changed;
    the IP lives in memory only; losing it costs nothing past restart,
    since startup already schedules a fresh check.
    """

    def __init__(
        self,
        store_path: Path,
        echo_url: str = DEFAULT_ECHO_URL,
        timeout_seconds: float = CHECK_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._store_path = store_path
        self._echo_url = echo_url
        self._timeout = timeout_seconds
        self._client = client
        self._owns_client = client is None
        self._port: int | None = self._load_port()
        self._ip: str | None = None
        self._confirmed_at: float | None = None
        self._in_flight: asyncio.Task[str | None] | None = None

    # -- the port: set once by a person, persisted ------------------------

    @property
    def port(self) -> int | None:
        return self._port

    def set_port(self, port: int) -> None:
        """Called from the admin page, not from config.toml.

        Unlike everything else install-time, this is meant to be changed
        by the owner without sudo or a restart - it is their router's
        forwarding choice to make, and the bridge has no opinion on it
        beyond remembering what they said.
        """
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._store_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"port": port}), encoding="utf-8")
        temporary.replace(self._store_path)
        self._port = port
        LOGGER.info("external port set to %d", port)

    def _load_port(self) -> int | None:
        if not self._store_path.exists():
            return None
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            port = raw.get("port")
            return int(port) if port is not None else None
        except (ValueError, OSError):
            return None

    # -- the IP: detected, never hand-set ---------------------------------

    @property
    def ip(self) -> str | None:
        """The last CONFIRMED value, however long ago that was.

        For DISPLAY only - the admin page showing the owner what the
        bridge currently believes, stale or not. Never read this to build
        a lease response; use what refresh() returns instead, which is
        None whenever this call did not just verify it.
        """
        return self._ip

    @property
    def confirmed_at(self) -> float | None:
        """Wall-clock seconds (time.time()) [ip] was last actually true."""
        return self._confirmed_at

    def start_background_refresh(self) -> None:
        """Startup's trigger. Fired and left running; nothing awaits this.

        The bridge must be locally operable whether or not the internet,
        or this one echo service, is reachable at all.
        """
        self._ensure_check()

    async def refresh(self) -> str | None:
        """A lease request's or the admin page's trigger. Blocks.

        Returns the address ONLY if this call - or one it happened to
        join in progress - just verified it. None on failure, even though
        [ip] may still hold an older value; the two questions are
        different and must not be answered with the same number.
        """
        return await self._ensure_check()

    def _ensure_check(self) -> asyncio.Task[str | None]:
        # No `await` between the check and the assignment, so this cannot
        # interleave with another caller doing the same thing - asyncio
        # only switches tasks at an await point, and there is not one
        # here. That is what makes the dedup safe without a lock.
        if self._in_flight is None or self._in_flight.done():
            self._in_flight = asyncio.ensure_future(self._check())
        return self._in_flight

    async def _check(self) -> str | None:
        try:
            client = await self._ensure_client()
            response = await client.get(self._echo_url, timeout=self._timeout)
            response.raise_for_status()
            ip = response.text.strip()
            if not ip:
                raise ValueError("empty response")
        except Exception as error:  # noqa: BLE001 - must never raise
            # Not treated as a fault on the door's behalf: this bridge may
            # be working perfectly and simply have no internet route this
            # minute. The old value is left exactly as it was.
            LOGGER.warning("could not confirm external address: %s", error)
            return None

        self._ip = ip
        self._confirmed_at = time.time()
        LOGGER.info("external address confirmed: %s", ip)
        return ip

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient()
        return self._client

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
