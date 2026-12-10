"""Rotating a credential, and learning the current addresses with it.

Rotation is NOT re-enrolment. It is the same device, proving itself with
the token it already holds, asking for a fresh one - and being told where
the bridge can be reached from away, which is the only automatic way a
client ever learns that the house's public address changed.

The authorisation rule under all of these: a live token plus the house
network, and deliberately NOT the enrolment phrase. Carrying the phrase
round to every device is the burden that makes people turn a feature off.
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

LAN = "http://192.168.1.126:8420"


class ScriptedTransport(httpx.AsyncBaseTransport):
    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self._responses = list(responses)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        answer = self._responses[0]
        if len(self._responses) > 1:
            self._responses.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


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


class Bridge:
    """The app plus the store behind it, so a test can assert on both."""

    def __init__(self, controller, tmp_path, *echo, claimed=True, port=45678):
        self.store = TokenStore(tmp_path / "devices.json")
        phrase = EnrolmentPhrase(tmp_path / "phrase.json")
        if claimed:
            phrase.claim("open sesame")
        self.external = ExternalAddress(
            tmp_path / "external_address.json",
            client=httpx.AsyncClient(transport=ScriptedTransport(*echo)),
        )
        if port is not None:
            self.external.set_port(port)
        self.app = create_app(
            Catalogue([controller]),
            TokenAuthenticator(self.store),
            self.store,
            EnrolmentPolicy(phrase=phrase),
            phrase,
            ActivityLog(tmp_path / "activity.json"),
            self.external,
            DeviceTypes([]),
            DeclaredDevices(tmp_path / "catalogue.json"),
        )

    def client(self, host="192.168.1.5") -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app, client=(host, 51000)),
            base_url=LAN,
        )

    def enrol(self, label="Polestar 4", owner="Brad") -> str:
        _, token = self.store.enrol(label, owner)
        return token


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_rotation_issues_a_different_token(controller, tmp_path):
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    async with bridge.client() as client:
        response = await client.post("/api/clients/rotate", headers=auth(old))

    assert response.status_code == 200
    fresh = response.json()["token"]
    assert fresh != old


async def test_the_old_token_stops_working(controller, tmp_path):
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    async with bridge.client() as client:
        fresh = (
            await client.post("/api/clients/rotate", headers=auth(old))
        ).json()["token"]

        # The whole purpose: exactly one credential is live afterwards.
        assert (await client.get("/api/door/garage", headers=auth(old))).status_code == 401
        assert (await client.get("/api/door/garage", headers=auth(fresh))).status_code == 200


async def test_rotation_keeps_who_the_device_is(controller, tmp_path):
    """The log answers "who opened the garage at 3am"; rotation must not
    turn a named device into an anonymous one."""
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol(label="Polestar 4", owner="Brad")

    async with bridge.client() as client:
        await client.post("/api/clients/rotate", headers=auth(old))

    live = [d for d in bridge.store.devices if not d.revoked]
    assert len(live) == 1
    assert live[0].label == "Polestar 4"
    assert live[0].owner == "Brad"


async def test_rotation_hands_back_the_current_addresses(controller, tmp_path):
    """The reason re-addressing rides on rotation at all."""
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    async with bridge.client() as client:
        body = (
            await client.post("/api/clients/rotate", headers=auth(old))
        ).json()

    assert body["addresses"]["lan"] == LAN
    assert body["addresses"]["external"] == "http://198.51.100.7:45678"


async def test_rotation_carries_a_changed_public_address(controller, tmp_path):
    """An ISP renewal is the case this exists for.

    The client enrolled when the house was at one address and comes home
    after it changed. Rotation is where it finds out.
    """
    bridge = Bridge(
        controller,
        tmp_path,
        httpx.Response(200, text="198.51.100.7"),
        httpx.Response(200, text="99.250.1.7"),
    )
    old = bridge.enrol()

    async with bridge.client() as client:
        first = (await client.post("/api/clients/rotate", headers=auth(old))).json()
        second = (
            await client.post("/api/clients/rotate", headers=auth(first["token"]))
        ).json()

    assert first["addresses"]["external"] == "http://198.51.100.7:45678"
    assert second["addresses"]["external"] == "http://99.250.1.7:45678"


async def test_rotation_does_not_want_the_enrolment_phrase(controller, tmp_path):
    """Explicitly: a claimed bridge, no phrase offered, rotation allowed.

    Enrolling something NEW on this same bridge is refused without the
    phrase - that contrast is the point, so both are asserted here.
    """
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    async with bridge.client() as client:
        rotated = await client.post("/api/clients/rotate", headers=auth(old))
        enrolled = await client.post("/api/clients", json={"label": "a new thing"})

    assert rotated.status_code == 200, "a live token on the LAN is enough"
    assert enrolled.status_code == 403, "but a NEW device still needs the phrase"


async def test_rotation_needs_a_live_token(controller, tmp_path):
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))

    async with bridge.client() as client:
        assert (
            await client.post("/api/clients/rotate", headers=auth("not-a-token"))
        ).status_code == 401
        assert (await client.post("/api/clients/rotate")).status_code == 401


async def test_a_rotated_token_cannot_rotate_again(controller, tmp_path):
    """Replay protection, and the thing that makes "exactly one live
    credential" hold even if an old reply is resent."""
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    async with bridge.client() as client:
        await client.post("/api/clients/rotate", headers=auth(old))
        again = await client.post("/api/clients/rotate", headers=auth(old))

    assert again.status_code == 401


async def test_rotation_is_refused_from_off_the_house_network(controller, tmp_path):
    """The remote route must not be able to rotate.

    A token that leaked could otherwise be refreshed indefinitely from
    anywhere, and revoking it from the admin page would never catch up.
    Being at home is what bounds that.
    """
    bridge = Bridge(controller, tmp_path, httpx.Response(200, text="198.51.100.7"))
    old = bridge.enrol()

    # Genuinely global, which is the whole condition being tested.
    # The documentation ranges cannot stand in here: Python's ipaddress
    # counts 198.51.100.0/24 and its siblings as PRIVATE, so a policy
    # that admits the house network would admit them too.
    async with bridge.client(host="8.8.8.8") as client:
        response = await client.post("/api/clients/rotate", headers=auth(old))

    assert response.status_code == 403


async def test_rotation_works_with_no_remote_route_to_offer(controller, tmp_path):
    """A fresh token must not depend on the internet being up."""
    bridge = Bridge(controller, tmp_path, httpx.ConnectError("no route"))
    old = bridge.enrol()

    async with bridge.client() as client:
        response = await client.post("/api/clients/rotate", headers=auth(old))

    body = response.json()
    assert response.status_code == 200
    assert body["token"]
    assert "external" not in body["addresses"]
