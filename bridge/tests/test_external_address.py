"""The bridge's own belief about where it can be reached from outside.

The rule under all of these: a failed check must never be indistinguishable
from a stale success. [ip] can go on showing an old value forever; refresh()
must say None the moment it cannot back that value up right now.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from garagebridge.external_address import ExternalAddress



class ScriptedTransport(httpx.AsyncBaseTransport):
    """Answers in order, so a test can make the second call behave
    differently from the first - exactly what distinguishes "never
    checked" from "checked and failed" from "checked and confirmed"."""

    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if not self._responses:
            raise AssertionError("ScriptedTransport ran out of scripted responses")
        answer = self._responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def address(tmp_path, *responses) -> tuple[ExternalAddress, ScriptedTransport]:
    transport = ScriptedTransport(*responses)
    client = httpx.AsyncClient(transport=transport)
    return (
        ExternalAddress(tmp_path / "external_address.json", client=client),
        transport,
    )


def ok(ip: str) -> httpx.Response:
    return httpx.Response(200, text=ip)


async def test_a_fresh_bridge_has_no_opinion_yet(tmp_path):
    external, _ = address(tmp_path)
    assert external.ip is None
    assert external.port is None


async def test_the_port_is_set_once_and_persists(tmp_path):
    external, _ = address(tmp_path)
    external.set_port(45678)
    assert external.port == 45678

    # A fresh instance over the same file - standing in for a restart.
    reloaded, _ = address(tmp_path)
    assert reloaded.port == 45678


async def test_a_successful_refresh_updates_both_ip_and_confirmed_at(tmp_path):
    external, _ = address(tmp_path, ok("198.51.100.7"))

    result = await external.refresh()

    assert result == "198.51.100.7"
    assert external.ip == "198.51.100.7"
    assert external.confirmed_at is not None


async def test_a_failed_refresh_returns_none_but_keeps_the_old_value(tmp_path):
    external, transport = address(
        tmp_path, ok("198.51.100.7"), httpx.ConnectError("no route")
    )

    first = await external.refresh()
    assert first == "198.51.100.7"

    second = await external.refresh()

    # The ONE rule this module exists to enforce: refresh() says None
    # the instant it cannot back the value up, even though ip still
    # remembers the old one for the admin page to show.
    assert second is None, "a failed check must not be mistaken for a fresh one"
    assert external.ip == "198.51.100.7", "the old value is not discarded"
    assert transport.calls == 2


async def test_concurrent_callers_share_one_check(tmp_path):
    gate = asyncio.Event()

    class SlowTransport(httpx.AsyncBaseTransport):
        def __init__(self) -> None:
            self.calls = 0

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            self.calls += 1
            await gate.wait()
            return ok("198.51.100.7")

    transport = SlowTransport()
    external = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=transport),
    )

    # Three "requests" landing while the first check is still in flight -
    # a lease request arriving mid-startup-check, say, or two devices
    # reconnecting to the LAN within moments of each other. All three are
    # scheduled before anything actually runs, and the one sleep(0) lets
    # every one of them reach its own `await` on the shared check BEFORE
    # the gate opens - otherwise the first check can finish before the
    # third caller ever looks, and it would rightly start a fresh one.
    first = asyncio.ensure_future(external.refresh())
    second = asyncio.ensure_future(external.refresh())
    third = asyncio.ensure_future(external.refresh())
    await asyncio.sleep(0)

    gate.set()
    results = await asyncio.gather(first, second, third)

    assert results == ["198.51.100.7"] * 3
    assert transport.calls == 1, "one echo request serves every waiting caller"


async def test_background_refresh_never_blocks_the_caller(tmp_path):
    gate = asyncio.Event()

    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await gate.wait()
            return ok("198.51.100.7")

    external = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=SlowTransport()),
    )

    # Startup's call: returns immediately, the check still pending.
    external.start_background_refresh()
    assert external.ip is None, "nothing confirmed yet - and nothing was awaited"

    gate.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)

    assert external.ip == "198.51.100.7"


async def test_a_lease_request_joins_a_check_startup_already_began(tmp_path):
    gate = asyncio.Event()

    class SlowTransport(httpx.AsyncBaseTransport):
        def __init__(self) -> None:
            self.calls = 0

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            self.calls += 1
            await gate.wait()
            return ok("198.51.100.7")

    transport = SlowTransport()
    external = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=transport),
    )

    external.start_background_refresh()
    await asyncio.sleep(0)
    leased = asyncio.ensure_future(external.refresh())
    await asyncio.sleep(0)

    gate.set()
    result = await leased

    assert result == "198.51.100.7"
    assert transport.calls == 1, "the lease request reused startup's own attempt"
