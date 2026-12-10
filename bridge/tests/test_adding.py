"""Adding and removing a device over HTTP, as the admin page does it.

The page is deliberately ignorant: it draws three dropdowns and whatever
fields the bridge hands it, and knows nothing about garage doors, Meross
or device keys. These tests are written the same way - they ask the API
what can be added and then add it - so they would keep working for a
product that does not exist yet, and they fail if the page is ever
required to know something only a driver should.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.catalogue import Catalogue
from garagebridge.declared import DeclaredDevices, DeviceSpec
from garagebridge.drivers import DeviceTypes
from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.external_address import ExternalAddress
from garagebridge.meross.meross_door_driver import MerossDoorDriver
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.simulated import SimulatedDoorDriver
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.tokens import TokenStore

TOKEN = "a-token-long-enough-to-be-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
# An unclaimed bridge has no phrase, so an empty one is accepted - the
# admin page's credential, standing in for a browser with no token.
ADMIN = {"X-Enrolment-Phrase": ""}
# For a claimed bridge, where the phrase is a real gate.
PHRASE = "a-real-phrase"
KEYED = {"X-Enrolment-Phrase": PHRASE}

# A complete answer to every question the simulated door asks. The
# travel times are in here because they have no defaults: nothing in
# the bridge has seen anybody's door, so it cannot supply them.
A_DOOR = {
    "model": "simulation.door",
    "name": "Left bay",
    "open_seconds": "12.5",
    "close_seconds": "11",
}


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def declared(tmp_path) -> DeclaredDevices:
    return DeclaredDevices(tmp_path / "catalogue.json")


@pytest.fixture
def catalogue() -> Catalogue:
    """Empty, which is how a fresh bridge starts now."""
    return Catalogue([])


@pytest.fixture
def client(tmp_path, clock, declared, catalogue):
    return a_client(tmp_path, clock, declared, catalogue)


@pytest.fixture
def locked(tmp_path, clock, declared, catalogue):
    """A CLAIMED bridge, where the phrase is a real gate.

    Until a bridge is claimed there is no phrase to present, and being on
    the house network is the only credential there is - so the tests
    about who may change things have to be run against one that has been
    claimed, or they pass for the wrong reason.
    """
    return a_client(tmp_path, clock, declared, catalogue, claimed=PHRASE)


def a_client(tmp_path, clock, declared, catalogue, claimed: str = ""):
    store = TokenStore(tmp_path / "devices.json")
    store.adopt("test", TOKEN)
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    if claimed:
        phrase.claim(claimed)
    app = create_app(
        catalogue,
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(phrase=phrase),
        phrase,
        ActivityLog(tmp_path / "activity.json"),
        ExternalAddress(tmp_path / "external_address.json"),
        DeviceTypes([MerossDoorDriver(clock), SimulatedDoorDriver(clock)]),
        declared,
    )
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 51000)),
        base_url="http://bridge",
    )


# -- what can be added ---------------------------------------------------


async def test_the_offer_is_one_request_for_three_dropdowns(client):
    """Picking a type filters the makes and a make filters the models, so
    they are three views of one answer. Fetched separately, the page could
    hold a model beside a manufacturer that does not make it."""
    async with client as http:
        body = (await http.get("/api/device-types", headers=ADMIN)).json()

    family = body["types"][0]
    assert family["label"] == "Garage Door"
    assert [m["name"] for m in family["manufacturers"]] == ["Meross", "Simulation"]
    assert family["manufacturers"][0]["models"][0]["fields"][0]["name"] == "name"


async def test_only_an_administrator_may_see_what_can_be_added(locked):
    """On a claimed bridge. A car holds a token and has no business
    knowing what products this build can drive."""
    async with locked as http:
        assert (await http.get("/api/device-types", headers=AUTH)).status_code == 403
        assert (await http.get("/api/device-types", headers=KEYED)).status_code == 200


# -- adding --------------------------------------------------------------


async def test_a_device_added_is_answering_immediately(client, declared):
    """No restart. The owner adds a door and it is there - which is the
    whole reason the catalogue stopped being immutable."""
    async with client as http:
        made = await http.post("/api/devices", headers=ADMIN, json=A_DOOR)
        pressed = await http.post("/api/door/left-bay/press", headers=AUTH)
        listed = (await http.get("/api/devices", headers=AUTH)).json()

    assert made.status_code == 201
    assert made.json()["id"] == "left-bay"
    assert pressed.status_code == 202
    assert [d["id"] for d in listed["devices"]] == ["left-bay"]
    # And written down, so a restart keeps it.
    assert [s.identifier for s in declared.devices] == ["left-bay"]


async def test_the_id_comes_from_the_name_and_numbers_itself(client):
    """Two doors both called Garage is a thing people do."""
    async with client as http:
        first = await http.post("/api/devices", headers=ADMIN, json=A_DOOR)
        second = await http.post("/api/devices", headers=ADMIN, json=A_DOOR)

    assert first.json()["id"] == "left-bay"
    assert second.json()["id"] == "left-bay-2"
    assert second.json()["name"] == "Left bay"


async def test_a_refused_value_names_the_field(client):
    """So the page can mark one box instead of showing a sentence about
    the whole form."""
    async with client as http:
        refused = await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100",
            "name": "Garage",
            "open_seconds": "12.5",
            "close_seconds": "11",
            "host": "192.0.2.9",
            "device_key": "k",
            "device_uuid": "u",
            "channel": "1.5",
        })

    assert refused.status_code == 400
    assert refused.json()["detail"] == {
        "field": "channel", "problem": "must be a whole number"
    }


async def test_a_missing_answer_names_its_field(client):
    async with client as http:
        refused = await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100", "name": "Garage",
            "open_seconds": "12.5", "close_seconds": "11",
        })
    assert refused.json()["detail"]["field"] == "host"


async def test_a_door_cannot_be_added_without_its_travel_time(client):
    """The bridge has never seen anybody's door and must not pretend.

    It shipped 12.0 and 11.0 as defaults for a while - one particular
    door in one particular garage, measured with a stopwatch, offered to
    everyone else as though it were known. A wrong open time is not
    harmless: it decides whether the next press stops the door or closes
    it.
    """
    async with client as http:
        refused = await http.post("/api/devices", headers=ADMIN, json={
            "model": "simulation.door", "name": "Left bay",
        })

    assert refused.status_code == 400
    assert refused.json()["detail"]["field"] == "open_seconds"


async def test_a_default_stands_in_for_an_untouched_box(client, declared):
    """An HTML form submits an empty string for a box nobody typed in.

    Only where the bridge genuinely owns the answer - `channel` is a
    property of the model just picked. The travel times have no default
    because nothing here has seen the door.
    """
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100", "name": "Garage",
            "open_seconds": "12.5", "close_seconds": "11",
            "host": "192.0.2.9", "device_key": "k", "device_uuid": "u",
            "channel": "",
        })

    values = declared.devices[0].values
    assert values["channel"] == 0
    assert values["open_seconds"] == 12.5


async def test_the_grace_period_is_not_a_question(client, declared):
    """It is how long this bridge waits before calling a close failed -
    its own tolerance, not a fact about anybody's door. Nobody filling
    in the form has a basis for choosing a different number, so it is
    not asked and not stored.
    """
    async with client as http:
        body = (await http.get("/api/device-types", headers=ADMIN)).json()
        await http.post("/api/devices", headers=ADMIN, json=A_DOOR)

    asked = [
        f["name"]
        for family in body["types"]
        for maker in family["manufacturers"]
        for model in maker["models"]
        for f in model["fields"]
    ]
    assert "close_grace_seconds" not in asked
    assert "close_grace_seconds" not in declared.devices[0].values


def test_a_grace_period_on_file_is_still_honoured(clock):
    """Not settable is not the same as not read.

    A device declared when the form still asked for it keeps whatever it
    was given; a new one gets the bridge's own figure. Silently ignoring
    a stored setting is how travel_seconds sat in a config file doing
    nothing for weeks.
    """
    from garagebridge.door_controller import DEFAULT_CLOSE_GRACE_SECONDS
    from garagebridge.declared import DeviceSpec as Spec

    driver = MerossDoorDriver(clock)
    wired = {"host": "192.0.2.1", "device_key": "k", "device_uuid": "u"}

    tuned = driver.build(Spec("a", "A", "meross.msg100",
                              dict(wired, close_grace_seconds=9.0)))
    plain = driver.build(Spec("b", "B", "meross.msg100", dict(wired)))

    assert tuned._close_grace_seconds == 9.0
    assert plain._close_grace_seconds == DEFAULT_CLOSE_GRACE_SECONDS


async def test_a_model_this_build_does_not_have_is_refused(client):
    async with client as http:
        refused = await http.post("/api/devices", headers=ADMIN, json={
            "model": "ratgdo.v25", "name": "Shed",
        })
    assert refused.status_code == 400
    assert "ratgdo" in refused.json()["detail"]


async def test_adding_needs_the_administrator_credential(locked):
    """A car holds a token and may read the listing to draw its tiles.
    It may not decide what exists.

    On a CLAIMED bridge: before that, being on the house network is the
    only credential there is, which is the same rule enrolment runs on.
    """
    async with locked as http:
        refused = await http.post("/api/devices", headers=AUTH, json=A_DOOR)
        allowed = await http.post("/api/devices", headers=KEYED, json=A_DOOR)
        gone = await http.delete("/api/devices/left-bay", headers=AUTH)

    assert refused.status_code == 403
    assert allowed.status_code == 201
    assert gone.status_code == 403


# -- secrets -------------------------------------------------------------


async def test_a_device_key_is_never_returned(client, declared):
    """Write-only. It is accepted, saved, and never readable again -
    masking it would mean the real value is still in the response and
    only the page is pretending."""
    async with client as http:
        made = await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100", "name": "Garage",
            "open_seconds": "12.5", "close_seconds": "11",
            "host": "192.0.2.9", "device_key": "the-one-real-secret",
            "device_uuid": "u",
        })
        listed = await http.get("/api/devices", headers=AUTH)

    assert "the-one-real-secret" not in made.text
    assert "the-one-real-secret" not in listed.text
    # Saved, though - the bridge still has to talk to the device.
    assert declared.devices[0].values["device_key"] == "the-one-real-secret"


# -- removing ------------------------------------------------------------


async def test_removing_stops_it_answering_and_forgets_it(client, declared):
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_DOOR)
        gone = await http.delete("/api/devices/left-bay", headers=ADMIN)
        after = await http.get("/api/door/left-bay", headers=AUTH)

    assert gone.status_code == 200
    assert after.status_code == 404
    assert declared.devices == ()


async def test_removing_something_that_is_not_there_is_a_404(client):
    async with client as http:
        assert (await http.delete(
            "/api/devices/nothing", headers=ADMIN)).status_code == 404


async def test_history_outlives_the_device(client, tmp_path):
    """A door having been removed does not unpress it. The entries stay,
    and show the id once nothing in the catalogue claims the name."""
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_DOOR)
        await http.post("/api/door/left-bay/press", headers=AUTH)
        await http.delete("/api/devices/left-bay", headers=ADMIN)
        events = (await http.get("/api/activity", headers=ADMIN)).json()["events"]

    actions = [e["action"] for e in events]
    assert "press" in actions and "add" in actions and "remove" in actions
    assert all(e["device"] == "left-bay" for e in events)


# -- searching for something to add --------------------------------------


async def test_a_model_that_cannot_be_searched_refuses_rather_than_empties(client):
    """409 with the advice, not 200 with nothing.

    "Found nothing" and "cannot look" send somebody to different places,
    and the second one must not have them checking a network that was
    never going to be searched.
    """
    async with client as http:
        refused = await http.post(
            "/api/device-types/simulation.door/probe", headers=ADMIN, json={})

    assert refused.status_code == 409
    assert "nothing to search for" in refused.json()["detail"]


async def test_searching_for_an_unknown_model_is_refused(client):
    async with client as http:
        refused = await http.post(
            "/api/device-types/ratgdo.v25/probe", headers=ADMIN, json={})
    assert refused.status_code == 400


async def test_searching_needs_the_administrator_credential(locked):
    """It sweeps the subnet. A car with a token does not get to do that."""
    async with locked as http:
        assert (await http.post(
            "/api/device-types/meross.msg100/probe",
            headers=AUTH, json={})).status_code == 403


async def test_the_search_answers_with_a_list_and_the_already_flag(
    tmp_path, clock, declared, catalogue, monkeypatch
):
    """The whole contract the page relies on, over HTTP."""
    from garagebridge.drivers import Found
    import garagebridge.meross.meross_door_driver as meross

    async def two_doors(self, values):
        return [
            Found(identity="U#0", label="MSG100 at 192.0.2.5, door 1",
                  detail="uuid U, channel 0",
                  values={"host": "192.0.2.5", "device_uuid": "U", "channel": 0}),
            Found(identity="U#1", label="MSG100 at 192.0.2.5, door 2",
                  detail="uuid U, channel 1",
                  values={"host": "192.0.2.5", "device_uuid": "U", "channel": 1}),
        ]

    monkeypatch.setattr(meross.MerossDoorDriver, "probe", two_doors)
    declared.add(DeviceSpec("one", "One", "meross.msg100",
                            {"device_uuid": "U", "channel": 0}))

    async with a_client(tmp_path, clock, declared, catalogue) as http:
        body = (await http.post(
            "/api/device-types/meross.msg100/probe",
            headers=ADMIN, json={"device_key": "k"})).json()

    found = body["found"]
    # Both are listed. The one already connected is flagged, not dropped -
    # a missing entry is how somebody loses track of the door they came
    # here to add.
    assert [f["label"] for f in found] == [
        "MSG100 at 192.0.2.5, door 1", "MSG100 at 192.0.2.5, door 2"]
    assert [f["already"] for f in found] == [True, False]
    # And each carries what picking it would fill in.
    assert found[1]["values"]["channel"] == 1


# -- getting a value instead of hunting for it ---------------------------


async def test_a_field_can_declare_how_its_value_is_fetched(client):
    """The page renders a button and inputs it does not understand.

    Nothing in the page knows what a Meross account is; it is told that
    this field can be fetched, what the fetch needs, and what to call
    the button.
    """
    async with client as http:
        body = (await http.get("/api/device-types", headers=ADMIN)).json()

    msg100 = body["types"][0]["manufacturers"][0]["models"][0]
    key = next(f for f in msg100["fields"] if f["name"] == "device_key")
    # Two words on the button; the sentence is a tooltip. A button wide
    # enough to explain itself crowds out everything beside it.
    assert key["fetch"]["label"] == "Fetch key"
    assert len(key["fetch"]["label"].split()) <= 2
    assert "Meross account" in key["fetch"]["title"]
    assert [i["name"] for i in key["fetch"]["inputs"]] == ["email", "password"]
    # The password box is a password box.
    password = key["fetch"]["inputs"][1]
    assert password["kind"] == "secret"
    # Somebody being asked for an account password by a box on their
    # wifi is owed a line about where it goes - on HOVER. There is
    # nowhere to put a paragraph, which is the point.
    assert "not saved" in password["help"].lower()
    assert "note" not in key["fetch"]


async def test_a_fetch_nobody_declared_is_refused(client):
    async with client as http:
        refused = await http.post(
            "/api/device-types/meross.msg100/fetch",
            headers=ADMIN, json={"action": "something.else"})
    assert refused.status_code == 400


async def test_a_failed_fetch_says_why_without_echoing_the_password(
    client, monkeypatch
):
    """The message is shown to whoever pressed the button, so it has to
    be useful - and must never carry what they typed, because an error
    ends up in a journal somebody pastes into a bug report."""
    import garagebridge.meross.keyfetch as keyfetch

    async def refuses(email, password, region=""):
        raise keyfetch.KeyFetchError(
            "Meross would not accept that login. Check the email address "
            "and password you use in the Meross app.")

    monkeypatch.setattr(keyfetch, "account_details", refuses)

    async with client as http:
        failed = await http.post(
            "/api/device-types/meross.msg100/fetch", headers=ADMIN, json={
                "action": "meross.account-key",
                "email": "someone@example.com",
                "password": "hunter2",
            })

    assert failed.status_code == 502
    assert "would not accept" in failed.json()["detail"]
    assert "hunter2" not in failed.text


async def test_a_fetched_value_comes_back_for_the_field_that_asked(
    client, monkeypatch
):
    import garagebridge.meross.keyfetch as keyfetch

    async def signs_in(email, password, region=""):
        return "the-account-key", [{"name": "Garage", "type": "msg100",
                                    "uuid": "u"}]

    monkeypatch.setattr(keyfetch, "account_details", signs_in)

    async with client as http:
        got = await http.post(
            "/api/device-types/meross.msg100/fetch", headers=ADMIN, json={
                "action": "meross.account-key",
                "email": "someone@example.com",
                "password": "hunter2",
            })

    assert got.json() == {"values": {"device_key": "the-account-key"}}


# -- reusing what the bridge already knows -------------------------------


async def test_a_known_key_is_offered_by_name_only(client, declared):
    """The NAMES of fields this bridge could fill in, never the values.

    A saved secret handed to a browser so the browser can hand it back
    is a secret that has been in two more places than it needed to be.
    """
    declared.add(DeviceSpec("garage", "Garage", "meross.msg100", {
        "host": "192.0.2.9", "device_key": "the-account-key",
        "device_uuid": "u", "channel": 0,
    }))

    async with client as http:
        body = (await http.get("/api/device-types", headers=ADMIN)).json()

    msg100 = body["types"][0]["manufacturers"][0]["models"][0]
    assert msg100["knownFields"] == ["device_key"]
    # Nowhere in the whole response, not just not in that field.
    assert "the-account-key" not in str(body)


async def test_nothing_is_offered_when_nothing_is_known(client):
    async with client as http:
        body = (await http.get("/api/device-types", headers=ADMIN)).json()
    msg100 = body["types"][0]["manufacturers"][0]["models"][0]
    assert "knownFields" not in msg100


async def test_a_device_can_be_added_with_a_key_it_never_saw(client, declared):
    """The second door in a house. The page sends `reuse` and no key;
    the bridge fills it in from the opener it already drives."""
    declared.add(DeviceSpec("garage", "Garage", "meross.msg100", {
        "host": "192.0.2.9", "device_key": "the-account-key",
        "device_uuid": "aaaa", "channel": 0,
    }))

    async with client as http:
        made = await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100", "name": "Left bay",
            "open_seconds": "12.5", "close_seconds": "11",
            "host": "192.0.2.10", "device_uuid": "bbbb", "channel": 1,
            "reuse": True,
        })

    assert made.status_code == 201
    saved = next(s for s in declared.devices if s.identifier == "left-bay")
    assert saved.values["device_key"] == "the-account-key"


async def test_a_key_that_was_typed_beats_the_one_on_file(client, declared):
    """Entering a different key says the new device is on another
    account, and the answer to that is to believe them."""
    declared.add(DeviceSpec("garage", "Garage", "meross.msg100", {
        "host": "192.0.2.9", "device_key": "the-old-account",
        "device_uuid": "aaaa", "channel": 0,
    }))

    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json={
            "model": "meross.msg100", "name": "Left bay",
            "open_seconds": "12.5", "close_seconds": "11",
            "host": "192.0.2.10", "device_uuid": "bbbb",
            "device_key": "a-different-account", "reuse": True,
        })

    saved = next(s for s in declared.devices if s.identifier == "left-bay")
    assert saved.values["device_key"] == "a-different-account"


async def test_a_search_that_finds_nothing_comes_back_with_the_reason(
    client, monkeypatch
):
    """Shown under "Devices found" in place of a list."""
    import garagebridge.meross.meross_door_driver as meross

    async def finds_nothing(self, values):
        return []

    monkeypatch.setattr(meross.MerossDoorDriver, "probe", finds_nothing)

    async with client as http:
        body = (await http.post(
            "/api/device-types/meross.msg100/probe",
            headers=ADMIN, json={})).json()

    assert body["found"] == []
    assert "same network" in body["hint"]


async def test_a_search_that_finds_something_carries_no_hint(
    client, monkeypatch
):
    """It is the answer to an empty result, not a standing note."""
    from garagebridge.drivers import Found
    import garagebridge.meross.meross_door_driver as meross

    async def finds_one(self, values):
        return [Found(identity="u", label="192.0.2.5")]

    monkeypatch.setattr(meross.MerossDoorDriver, "probe", finds_one)

    async with client as http:
        body = (await http.post(
            "/api/device-types/meross.msg100/probe",
            headers=ADMIN, json={})).json()

    assert "hint" not in body


# -- changing what an owner is entitled to change ------------------------


A_MEROSS = {
    "model": "meross.msg100", "name": "Garage",
    "open_seconds": "12.5", "close_seconds": "11",
    "host": "192.0.2.9", "device_key": "the-secret", "device_uuid": "uuid-one",
}


async def test_only_labels_and_timings_can_be_changed(client):
    """Not the address, not the serial, not the key.

    An address is what the device SAID, so hand-editing it would be
    inventing hardware; a secret cannot be offered for editing without
    being shown first.

    The editable set grows when something genuinely belongs to the
    owner - module_window_seconds is the Meross app's door duration,
    which only they can read - so the list is asserted alongside the
    rule it exists for: everything DISCOVERED or secret stays out.
    """
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_MEROSS)
        body = (await http.get("/api/devices/garage/settings",
                               headers=ADMIN)).json()

    offered = [f["name"] for f in body["fields"]]
    assert offered == ["name", "open_seconds", "close_seconds"]
    for withheld in ("host", "device_uuid", "device_key", "channel"):
        assert withheld not in offered, f"{withheld} is not the owner's to type"
    assert "the-secret" not in str(body)


async def test_a_name_changes_without_the_id_moving(client, declared):
    """The whole reason a name is a label: routes, the activity log and
    whatever each client stored all key on the id."""
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_MEROSS)
        changed = await http.patch("/api/devices/garage", headers=ADMIN,
                                   json={"name": "Left bay"})
        still_there = await http.get("/api/door/garage", headers=AUTH)

    assert changed.status_code == 200
    assert changed.json()["name"] == "Left bay"
    assert changed.json()["id"] == "garage"
    assert still_there.status_code == 200
    saved = declared.find("garage")
    assert saved.name == "Left bay" and saved.identifier == "garage"


async def test_a_timing_change_reaches_the_running_door(client, catalogue):
    """Doors are handed their travel times when they are built, so the
    device is rebuilt - not reached into."""
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_MEROSS)
        before = catalogue.find("garage")
        await http.patch("/api/devices/garage", headers=ADMIN,
                         json={"open_seconds": "18.5"})
        after = catalogue.find("garage")

    assert after is not before, "the door should have been rebuilt"
    assert after._open_seconds == 18.5


async def test_what_is_not_sent_is_not_changed(client, declared):
    """A page sending one box must not blank the others."""
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_MEROSS)
        await http.patch("/api/devices/garage", headers=ADMIN,
                         json={"name": "Left bay"})

    values = declared.find("garage").values
    assert values["open_seconds"] == 12.5
    assert values["device_key"] == "the-secret"
    assert values["device_uuid"] == "uuid-one"


async def test_a_refused_change_names_its_field_and_saves_nothing(
    client, declared
):
    async with client as http:
        await http.post("/api/devices", headers=ADMIN, json=A_MEROSS)
        refused = await http.patch("/api/devices/garage", headers=ADMIN,
                                   json={"open_seconds": "soon"})

    assert refused.status_code == 400
    assert refused.json()["detail"]["field"] == "open_seconds"
    assert declared.find("garage").values["open_seconds"] == 12.5


async def test_changing_something_that_is_not_there_is_a_404(client):
    async with client as http:
        assert (await http.patch("/api/devices/nothing", headers=ADMIN,
                                 json={"name": "x"})).status_code == 404


async def test_changing_needs_the_administrator_credential(locked):
    async with locked as http:
        await http.post("/api/devices", headers=KEYED, json=A_MEROSS)
        refused = await http.patch("/api/devices/garage", headers=AUTH,
                                   json={"name": "Left bay"})
    assert refused.status_code == 403
