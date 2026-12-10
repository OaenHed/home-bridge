from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.catalogue import Catalogue
from garagebridge.declared import DeclaredDevices
from garagebridge.door_controller import DEFAULT_PULSE_SPACING_SECONDS as SPACING
from garagebridge.door_controller import DoorController
from garagebridge.drivers import DeviceTypes
from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.external_address import ExternalAddress
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.simulated import SimulatedDoorDevice
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.tokens import TokenStore

TOKEN = "a-token-long-enough-to-be-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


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


@pytest.fixture
def client(controller: DoorController, tmp_path) -> httpx.AsyncClient:
    store = TokenStore(tmp_path / "devices.json")
    store.adopt("test", TOKEN)
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    app = create_app(
        Catalogue([controller]), TokenAuthenticator(store), store,
        EnrolmentPolicy(phrase=phrase), phrase,
        ActivityLog(tmp_path / "activity.json"),
        ExternalAddress(tmp_path / "external_address.json"),
        DeviceTypes([]),
        DeclaredDevices(tmp_path / "catalogue.json"),
    )
    return httpx.AsyncClient(
        # A house-network address. Without one the ASGI transport presents
        # no client at all, which EnrolmentPolicy correctly refuses - so
        # every admin and enrolment route would 403 for the wrong reason.
        transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 51000)),
        base_url="http://bridge",
    )


async def test_health_needs_no_token(client):
    async with client:
        response = await client.get("/api/health")
    assert response.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong"}, {"Authorization": TOKEN}],
    ids=["none", "wrong", "not-bearer"],
)
async def test_door_endpoints_reject_bad_tokens(client, headers):
    async with client:
        assert (await client.get("/api/door/garage", headers=headers)).status_code == 401
        assert (await client.post("/api/door/garage/press", headers=headers)).status_code == 401


async def test_door_reports_a_complete_status(client):
    async with client:
        response = await client.get("/api/door/garage", headers=AUTH)

    body = response.json()
    assert body["position"] == "closed"
    assert body["label"] == "Closed"
    assert body["actionLabel"] == "Open"
    assert body["nextAction"] == "open"
    assert body["canPress"] is True
    assert body["moving"] is False
    assert body["sensorClosed"] is True
    assert body["closeFailed"] is False


async def test_press_returns_202_and_the_new_status(client):
    async with client:
        response = await client.post("/api/door/garage/press", headers=AUTH)

    assert response.status_code == 202
    body = response.json()
    assert body["result"] == "pressed"
    assert body["door"]["position"] == "opening"
    assert body["door"]["moving"] is True
    # Nothing on offer while it travels: this hardware cannot reach a
    # moving door, and the tile used to say "Stop" over a button that
    # did nothing. See garagebridge.presses.
    assert body["door"]["canPress"] is False


async def test_a_door_at_rest_is_never_refused(client, clock):
    """The bridge does not argue with a press. A wall button does not.

    It used to say "never refused" flat, and the hardware made a liar of
    it in one state: a door already travelling cannot be reached through
    an MSG100 at all. So the door is let arrive between presses and the
    rule stands everywhere else - no 409 for disagreeing with the
    caller, which is what this is here to pin.

    A press inside the pulse spacing is also refused, but that is about
    the opener's input rather than about arguing. See
    DEFAULT_PULSE_SPACING_SECONDS.
    """
    async with client:
        for _ in range(5):
            response = await client.post("/api/door/garage/press", headers=AUTH)
            assert response.status_code == 202
            assert response.json()["result"] == "pressed"
            clock.advance(16.0)
            await client.get("/api/door/garage", headers=AUTH)


async def test_there_is_no_open_or_close_verb(client):
    """Separate open/close would imply an intent the opener cannot be given.

    Spelt against a real door id. Now that the path carries one, bare
    /api/door/open reads as a door CALLED "open" and answers 405 - a true
    statement about the wrong thing. Asking the garage to open is the
    assertion worth keeping.
    """
    async with client:
        for verb in ("open", "close"):
            refused = await client.post(f"/api/door/garage/{verb}", headers=AUTH)
            assert refused.status_code == 404


async def test_devices_returns_a_list_not_a_single_door(client):
    """The shape is plural even while the bridge knows one thing.

    The app has modelled a nine-slot section since the start and a door
    lock is expected. A consumer written against an object rather than a
    list would have to be rewritten the day the second device arrives;
    written against a list it simply renders two.
    """
    # An enrolled token, NOT the enrolment phrase. A car has to be able to
    # draw its own tiles; the phrase guards changing things, not seeing
    # them - see list_devices.
    response = await client.get("/api/devices", headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["devices"], list)
    assert len(body["devices"]) == 1

    only = body["devices"][0]
    assert only["id"] == "garage"
    assert only["name"] == "Garage"
    # Still carries the full door status, so nothing is lost by wrapping.
    assert "position" in only and "actionLabel" in only


async def test_the_admin_page_is_served_on_the_house_network(client):
    response = await client.get("/admin")

    assert response.status_code == 200
    assert "Claim this bridge" in response.text


async def test_claiming_then_requires_the_phrase_to_enrol(client):
    """The hole this closes: wifi access alone minting garage credentials."""
    before = await client.post("/api/clients", json={"label": "no phrase yet"})
    assert before.status_code == 201, "unclaimed: the network alone decides"

    claimed = await client.post("/api/admin/claim", json={"phrase": "open sesame"})
    assert claimed.status_code == 201

    after = await client.post("/api/clients", json={"label": "should fail"})
    assert after.status_code == 403, "claimed: the phrase is now required"

    withPhrase = await client.post(
        "/api/clients",
        json={"label": "ok", "challenge": "open sesame"},
    )
    assert withPhrase.status_code == 201


async def test_a_bridge_cannot_be_claimed_twice_over_http(client):
    await client.post("/api/admin/claim", json={"phrase": "open sesame"})

    again = await client.post("/api/admin/claim", json={"phrase": "hijacked"})

    assert again.status_code == 409


async def test_listing_devices_needs_the_phrase_once_claimed(client):
    await client.post("/api/admin/claim", json={"phrase": "open sesame"})

    assert (await client.get("/api/clients")).status_code == 403
    allowed = await client.get(
        "/api/clients", headers={"X-Enrolment-Phrase": "open sesame"}
    )
    assert allowed.status_code == 200


async def test_the_log_can_name_who_pressed(client, caplog):
    """A door that opens remotely should say who opened it.

    This is the thing a shared secret could never do, and the reason
    per-device tokens are worth the machinery.
    """
    import logging

    enrolled = await client.post(
        "/api/clients", json={"label": "Pixel 7", "owner": "Anna"}
    )
    token = enrolled.json()["token"]

    with caplog.at_level(logging.INFO, logger="garagebridge.api"):
        await client.post(
            "/api/door/garage/press", headers={"Authorization": f"Bearer {token}"}
        )

    assert any("Pixel 7 (Anna) pressed" in r.getMessage() for r in caplog.records)


async def test_a_device_with_no_owner_still_logs_its_label(client, caplog):
    import logging

    enrolled = await client.post("/api/clients", json={"label": "Polestar 4"})
    token = enrolled.json()["token"]

    with caplog.at_level(logging.INFO, logger="garagebridge.api"):
        await client.post(
            "/api/door/garage/press", headers={"Authorization": f"Bearer {token}"}
        )

    assert any("Polestar 4 pressed" in r.getMessage() for r in caplog.records)


async def test_the_owner_is_listed(client):
    await client.post("/api/clients", json={"label": "Pixel 7", "owner": "Anna"})

    listed = await client.get("/api/clients")

    anna = [d for d in listed.json()["devices"] if d["label"] == "Pixel 7"][0]
    assert anna["owner"] == "Anna"


async def test_activity_can_be_filtered_to_one_device(client):
    """The point of the feature: "just the garage", without a grep."""
    enrolled = await client.post(
        "/api/clients", json={"label": "Pixel 7", "owner": "Anna"}
    )
    token = enrolled.json()["token"]
    await client.post("/api/door/garage/press", headers={"Authorization": f"Bearer {token}"})

    everything = await client.get("/api/activity")
    just_garage = await client.get("/api/activity?device=garage")

    kinds = {e["device"] for e in everything.json()["events"]}
    assert kinds == {"bridge", "garage"}, "enrolment and the press are both recorded"

    only = just_garage.json()["events"]
    assert [e["device"] for e in only] == ["garage"]
    assert only[0]["actor"] == "Pixel 7 (Anna)"
    assert only[0]["action"] == "press"


async def test_activity_needs_the_phrase_once_claimed(client):
    await client.post("/api/admin/claim", json={"phrase": "open sesame"})

    assert (await client.get("/api/activity")).status_code == 403
    allowed = await client.get(
        "/api/activity", headers={"X-Enrolment-Phrase": "open sesame"}
    )
    assert allowed.status_code == 200


async def test_activity_is_newest_first(client):
    enrolled = await client.post("/api/clients", json={"label": "one"})
    token = enrolled.json()["token"]
    await client.post("/api/door/garage/press", headers={"Authorization": f"Bearer {token}"})
    await client.post("/api/door/garage/press", headers={"Authorization": f"Bearer {token}"})

    events = (await client.get("/api/activity?device=garage")).json()["events"]

    assert len(events) == 2
    assert events[0]["at"] >= events[1]["at"]


async def test_re_enrolling_over_http_retires_the_old_token(client):
    first = await client.post("/api/clients", json={"label": "Pixel 7"})
    old = first.json()["token"]

    second = await client.post(
        "/api/clients", json={"label": "Pixel 7", "replaces": old}
    )
    new = second.json()["token"]

    assert second.status_code == 201
    # The old one is dead, the new one works.
    assert (await client.get(
        "/api/door/garage", headers={"Authorization": f"Bearer {old}"})).status_code == 401
    assert (await client.get(
        "/api/door/garage", headers={"Authorization": f"Bearer {new}"})).status_code == 200


async def test_an_unknown_replaces_value_does_not_block_enrolment(client):
    response = await client.post(
        "/api/clients",
        json={"label": "Pixel 7", "replaces": "something-this-bridge-never-issued"},
    )

    assert response.status_code == 201
    token = response.json()["token"]
    assert (await client.get(
        "/api/door/garage", headers={"Authorization": f"Bearer {token}"})).status_code == 200


async def test_the_press_carries_its_own_hold(client, clock):
    """The wire contract for the pause.

    holdSeconds travels with the press rather than living on the bridge,
    so the length of the flash on screen and the length of the lock on the
    door are one number instead of two that must agree.
    """
    async with client:
        # Open it, and let it finish.
        await client.post("/api/door/garage/press", headers=AUTH, json={"intent": "open"})
        clock.advance(16)
        await client.get("/api/door/garage", headers=AUTH)

        # A habit press on an already-open door, asking for three seconds.
        held = await client.post(
            "/api/door/garage/press", headers=AUTH,
            json={"intent": "open", "holdSeconds": 3.0},
        )
        assert held.status_code == 409

        clock.advance(1.0)
        refused = await client.post(
            "/api/door/garage/press", headers=AUTH, json={"intent": "close"},
        )
        assert refused.status_code == 429
        body = refused.json()
        assert body["result"] == "held"
        assert body["secondsRemaining"] == pytest.approx(2.0)
        # Carries the reason, for a caller that never saw the 409.
        assert body["interrupt"]["message"] == "Already open"
        assert body["door"]["position"] == "open", "nothing moved"


async def test_a_press_with_no_hold_locks_nothing(client, clock):
    """No floor. The bridge does not invent a pause nobody asked for."""
    async with client:
        await client.post("/api/door/garage/press", headers=AUTH, json={"intent": "open"})
        clock.advance(16)
        await client.get("/api/door/garage", headers=AUTH)

        first = await client.post(
            "/api/door/garage/press", headers=AUTH, json={"intent": "open"},
        )
        assert first.status_code == 409

        second = await client.post(
            "/api/door/garage/press", headers=AUTH, json={"intent": "close"},
        )
        assert second.status_code == 202


@pytest.mark.parametrize("absurd", [999999, 10.5, -1, "soon", True, None])
async def test_an_absurd_hold_cannot_wedge_the_door_shut(client, clock, absurd):
    """The one limit: a ceiling, never a floor.

    Ten seconds is the most anyone can ask for. The attention beat is
    three and the opener's soft-start is two, so a request near the
    ceiling is a caller bug, and a request past it is treated as no
    request at all. Without this, one malformed number locks a real
    garage against every client for as long as it likes.
    """
    async with client:
        await client.post("/api/door/garage/press", headers=AUTH, json={"intent": "open"})
        clock.advance(16)
        await client.get("/api/door/garage", headers=AUTH)

        await client.post(
            "/api/door/garage/press", headers=AUTH,
            json={"intent": "open", "holdSeconds": absurd},
        )
        again = await client.post(
            "/api/door/garage/press", headers=AUTH, json={"intent": "close"},
        )
        assert again.status_code == 202, f"{absurd!r} should lock nothing"


async def test_the_ceiling_admits_everything_reasonable(client, clock):
    """Ten is allowed; only past it is refused."""
    async with client:
        await client.post("/api/door/garage/press", headers=AUTH, json={"intent": "open"})
        clock.advance(16)
        await client.get("/api/door/garage", headers=AUTH)

        await client.post(
            "/api/door/garage/press", headers=AUTH,
            json={"intent": "open", "holdSeconds": 10.0},
        )
        clock.advance(9.0)
        held = await client.post(
            "/api/door/garage/press", headers=AUTH, json={"intent": "close"},
        )
        assert held.status_code == 429
        assert held.json()["secondsRemaining"] == pytest.approx(1.0)
