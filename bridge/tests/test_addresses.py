"""What the bridge hands a device when it enrols.

The rule throughout: the LAN entry is known to WORK (a request arrived over
it), and the external entry is either freshly confirmed or absent. There is
no third state where a client is handed something hopeful.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.bridge_addresses import BridgeAddresses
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


class ScriptedTransport(httpx.AsyncBaseTransport):
    """Answers in sequence; the last answer repeats once exhausted.

    The sequence matters for the stale case - confirmed once, unreachable
    afterwards - which is the one shape that could let an old address be
    passed off as a fresh one.
    """

    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        answer = self._responses[0]
        if len(self._responses) > 1:
            self._responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def external(tmp_path, *echo, port: int | None = 45678) -> ExternalAddress:
    address = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=ScriptedTransport(*echo)),
    )
    if port is not None:
        address.set_port(port)
    return address


# -- the policy, on its own -----------------------------------------------


async def test_the_lan_address_is_always_handed_over(tmp_path):
    book = BridgeAddresses(external(tmp_path, httpx.Response(200, text="198.51.100.7")))

    addresses = await book.as_json("http://192.168.1.126:8420")

    assert addresses["lan"] == "http://192.168.1.126:8420"


async def test_a_confirmed_external_address_is_built_from_ip_and_port(tmp_path):
    book = BridgeAddresses(external(tmp_path, httpx.Response(200, text="198.51.100.7")))

    addresses = await book.as_json("http://192.168.1.126:8420")

    assert addresses["external"] == "http://198.51.100.7:45678"


async def test_no_configured_port_means_no_external_entry(tmp_path):
    """A bridge used only from the house is a perfectly good bridge."""
    book = BridgeAddresses(
        external(tmp_path, httpx.Response(200, text="198.51.100.7"), port=None)
    )

    addresses = await book.as_json("http://192.168.1.126:8420")

    assert "external" not in addresses
    assert addresses["lan"] == "http://192.168.1.126:8420"


async def test_no_port_configured_does_not_even_ask(tmp_path):
    """Nothing to build an address out of, so nothing to confirm."""
    transport = ScriptedTransport(httpx.Response(200, text="198.51.100.7"))
    address = ExternalAddress(
        tmp_path / "external_address.json",
        client=httpx.AsyncClient(transport=transport),
    )
    book = BridgeAddresses(address)

    await book.as_json("http://192.168.1.126:8420")

    assert transport.calls == 0, "no port means the question is moot"


async def test_an_unconfirmable_address_is_omitted_not_guessed(tmp_path):
    book = BridgeAddresses(external(tmp_path, httpx.ConnectError("no route")))

    addresses = await book.as_json("http://192.168.1.126:8420")

    # The whole point: a client handed a wrong address spends a connection
    # attempt finding out, from wherever it is. Absence is kinder.
    assert "external" not in addresses


async def test_a_stale_address_is_never_passed_off_as_confirmed(tmp_path):
    """Confirmed once, then the internet goes away.

    [ip] still remembers 198.51.100.7 for the admin page's benefit - but
    an enrolment must not hand that over as though it were just checked.
    """
    address = external(
        tmp_path,
        httpx.Response(200, text="198.51.100.7"),
        httpx.ConnectError("no route"),
    )
    assert await address.refresh() == "198.51.100.7"
    book = BridgeAddresses(address)

    addresses = await book.as_json("http://192.168.1.126:8420")

    assert "external" not in addresses
    assert address.ip == "198.51.100.7", "still shown on the admin page"


# -- through the real enrol endpoint --------------------------------------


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


def build_client(controller, tmp_path, echo, port=45678) -> httpx.AsyncClient:
    store = TokenStore(tmp_path / "devices.json")
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    app = create_app(
        Catalogue([controller]),
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(phrase=phrase),
        phrase,
        ActivityLog(tmp_path / "activity.json"),
        external(tmp_path, echo, port=port),
        DeviceTypes([]),
        DeclaredDevices(tmp_path / "catalogue.json"),
    )
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 51000)),
        base_url="http://192.168.1.126:8420",
    )


async def test_enrolling_hands_back_both_addresses(controller, tmp_path):
    client = build_client(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    async with client:
        response = await client.post("/api/clients", json={"label": "Polestar 4"})

    assert response.status_code == 201
    addresses = response.json()["addresses"]
    # The LAN entry is the address this request actually arrived over -
    # not an interface list, not config.
    assert addresses["lan"] == "http://192.168.1.126:8420"
    assert addresses["external"] == "http://198.51.100.7:45678"


async def test_enrolling_still_works_with_no_remote_route(controller, tmp_path):
    """Enrolment must not fail because the internet is down."""
    client = build_client(
        controller, tmp_path, httpx.ConnectError("no route"), port=45678
    )
    async with client:
        response = await client.post("/api/clients", json={"label": "Pixel 7"})

    assert response.status_code == 201
    body = response.json()
    assert body["token"], "a token is still issued"
    assert "external" not in body["addresses"]
    assert body["addresses"]["lan"] == "http://192.168.1.126:8420"
