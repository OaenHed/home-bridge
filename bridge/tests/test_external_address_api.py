"""The three admin endpoints over the external address.

Ordinary door endpoints never appear here on purpose - this is the one
corner of the bridge that knows there is an internet at all, and nothing
about operating the garage should ever be able to tell.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.catalogue import Catalogue
from garagebridge.declared import DeclaredDevices
from garagebridge.door_controller import DoorController
from garagebridge.drivers import DeviceTypes
from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.external_address import ExternalAddress
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.simulated import SimulatedDoorDevice
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.tokens import TokenStore

PHRASE_HEADER = {"X-Enrolment-Phrase": "open sesame"}


class ScriptedTransport(httpx.AsyncBaseTransport):
    def __init__(self, response: httpx.Response | Exception) -> None:
        self._response = response
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def controller(clock: FakeClock) -> DoorController:
    return DoorController(
        device=SimulatedDoorDevice(clock=clock, travel_seconds=15.0),
        clock=clock,
        open_seconds=15.0,
        close_seconds=15.0,
    )


def build_client(controller, tmp_path, echo_response) -> httpx.AsyncClient:
    store = TokenStore(tmp_path / "devices.json")
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    phrase.claim("open sesame")
    external = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=ScriptedTransport(echo_response)),
    )
    app = create_app(
        Catalogue([controller]),
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(phrase=phrase),
        phrase,
        ActivityLog(tmp_path / "activity.json"),
        external,
        DeviceTypes([]),
        DeclaredDevices(tmp_path / "catalogue.json"),
    )
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 51000)),
        base_url="http://bridge",
    )


async def test_status_needs_the_phrase(controller, tmp_path):
    client = build_client(controller, tmp_path, httpx.Response(200, text="1.2.3.4"))
    async with client:
        assert (await client.get("/api/admin/external-address")).status_code == 403


async def test_a_fresh_bridge_reports_nothing_confirmed(controller, tmp_path):
    client = build_client(controller, tmp_path, httpx.Response(200, text="1.2.3.4"))
    async with client:
        response = await client.get(
            "/api/admin/external-address", headers=PHRASE_HEADER
        )

    body = response.json()
    assert body["ip"] is None
    assert body["port"] is None
    assert body["confirmedAt"] is None


async def test_setting_the_port_persists_it(controller, tmp_path):
    client = build_client(controller, tmp_path, httpx.Response(200, text="1.2.3.4"))
    async with client:
        set_response = await client.post(
            "/api/admin/external-address", json={"port": 45678}, headers=PHRASE_HEADER
        )
        assert set_response.status_code == 200

        status = await client.get(
            "/api/admin/external-address", headers=PHRASE_HEADER
        )
    assert status.json()["port"] == 45678


@pytest.mark.parametrize("bad_port", [0, 70000, "not-a-number", None])
async def test_an_invalid_port_is_refused(controller, tmp_path, bad_port):
    client = build_client(controller, tmp_path, httpx.Response(200, text="1.2.3.4"))
    async with client:
        response = await client.post(
            "/api/admin/external-address",
            json={"port": bad_port},
            headers=PHRASE_HEADER,
        )
    assert response.status_code == 400


async def test_check_now_blocks_and_reports_the_confirmed_address(
    controller, tmp_path
):
    client = build_client(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    async with client:
        response = await client.post(
            "/api/admin/external-address/refresh", headers=PHRASE_HEADER
        )

    body = response.json()
    assert body["ip"] == "198.51.100.7"
    assert body["confirmedAt"] is not None


async def test_check_now_reports_failure_honestly(controller, tmp_path):
    client = build_client(
        controller, tmp_path, httpx.ConnectError("no internet route")
    )
    async with client:
        response = await client.post(
            "/api/admin/external-address/refresh", headers=PHRASE_HEADER
        )

    # 200, not an error status - the BRIDGE is fine, the internet merely
    # is not reachable this second. The ip field says so honestly instead.
    assert response.status_code == 200
    assert response.json()["ip"] is None
