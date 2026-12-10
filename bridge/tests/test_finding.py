"""Searching the network for devices to add, and what the list has to say.

The rules being pinned here are the framework's, not any driver's:

    - the answer is always a LIST, because houses have two garage doors
      and nobody has exactly one security camera;
    - everything found is shown, including devices already connected -
      flagged, never dropped, because an absent entry and a connected one
      look the same to somebody hunting for the door that is missing;
    - a model that cannot be searched for says so, and is not reported as
      a search that found nothing.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.declared import DeclaredDevices, DeviceSpec
from garagebridge.drivers import DeviceDriver, DeviceTypes, Found
from garagebridge.fields import Field, FieldSet
from garagebridge.meross.meross_door_driver import MerossDoorDriver
from garagebridge.meross.protocol import MerossEnvelope
from garagebridge.simulated import SimulatedDoorDriver

UUID_ONE = "0123456789abcdef0123aabbccddeeff"
UUID_TWO = "fedcba9876543210fedc112233445566"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


# -- what a driver says it can do ---------------------------------------


def test_a_driver_cannot_be_searched_for_unless_it_says_so(clock):
    """The default is "cannot look", which is true of most things."""

    class Unsearchable(SimulatedDoorDriver):
        pass

    assert Unsearchable(clock).probeable is False


def test_a_model_that_cannot_be_searched_says_where_the_answers_come_from(clock):
    advice = SimulatedDoorDriver(clock).probe_advice
    assert "nothing to search for" in advice


def test_the_default_advice_names_the_manufacturer(clock):
    """The only general answer to "where do these values come from"."""

    class Imaginary(SimulatedDoorDriver):
        @property
        def manufacturer(self) -> str:
            return "Acme"

        @property
        def model(self) -> str:
            return "Door-o-matic"

        probe_advice = DeviceDriver.probe_advice

    advice = Imaginary(clock).probe_advice
    assert "Acme" in advice and "Door-o-matic" in advice
    assert "manufacturer" in advice


def test_the_offer_says_which_models_can_be_searched(clock):
    offered = DeviceTypes(
        [MerossDoorDriver(clock), SimulatedDoorDriver(clock)]
    ).as_json()["types"][0]["manufacturers"]
    models = {
        model["model"]: model
        for maker in offered
        for model in maker["models"]
    }
    assert models["meross.msg100"]["probeable"] is True
    assert "advice" not in models["meross.msg100"]
    assert models["simulation.door"]["probeable"] is False
    # Only where it is needed: advice beside a working search button
    # would be telling somebody to go and look up what the button finds.
    assert models["simulation.door"]["advice"]


# -- the framework marks what is already connected ----------------------


class Pretend(DeviceDriver):
    """A driver that finds whatever the test hands it."""

    def __init__(self, found: list[Found]) -> None:
        self._found = found

    model_key = "pretend.thing"
    family = "door"
    family_label = "Garage Door"
    manufacturer = "Pretend"
    model = "Thing"
    probeable = True

    @property
    def fields(self) -> FieldSet:
        return FieldSet((Field("name", "Name"),))

    async def probe(self, values: dict) -> list[Found]:
        return list(self._found)

    def identity_of(self, values: dict) -> str:
        return str(values.get("serial", ""))

    def build(self, spec):
        raise NotImplementedError


async def test_a_device_already_connected_is_flagged_not_hidden(tmp_path):
    """Dropping it would look, to somebody who cannot find their second
    door, exactly like the device having failed to answer."""
    declared = DeclaredDevices(tmp_path / "catalogue.json")
    declared.add(DeviceSpec("one", "One", "pretend.thing", {"serial": "AAA"}))

    types = DeviceTypes([Pretend([
        Found(identity="AAA", label="Thing at 1"),
        Found(identity="BBB", label="Thing at 2"),
    ])])
    found = await types.probe("pretend.thing", {}, declared)

    assert [f.label for f in found] == ["Thing at 1", "Thing at 2"]
    assert [f.already for f in found] == [True, False]


async def test_a_driver_never_sets_the_flag_itself(tmp_path):
    """It is the framework's to set - a driver has no business knowing
    what this bridge has already been told about."""
    declared = DeclaredDevices(tmp_path / "catalogue.json")
    types = DeviceTypes([Pretend([Found(identity="AAA", label="x", already=True)])])

    found = await types.probe("pretend.thing", {}, declared)
    assert found[0].already is False


async def test_a_device_of_another_model_does_not_count_as_connected(tmp_path):
    """Two drivers could use the same serial scheme; one bridge's door is
    not the other's just because the strings match."""
    declared = DeclaredDevices(tmp_path / "catalogue.json")
    declared.add(DeviceSpec("one", "One", "simulation.door", {"serial": "AAA"}))

    types = DeviceTypes([Pretend([Found(identity="AAA", label="x")])])
    found = await types.probe("pretend.thing", {}, declared)
    assert found[0].already is False


# -- the Meross search ---------------------------------------------------


def envelope_for(uuid: str, method: str, payload: dict | None = None) -> dict:
    return {
        "header": {
            "namespace": "Appliance.System.All",
            "method": method,
            "uuid": uuid,
            "sign": "whatever",
        },
        "payload": payload or {},
    }


def doors_payload(channels: list[int], firmware: str = "7.1.1") -> dict:
    return {
        "all": {
            "system": {"firmware": {"version": firmware}},
            "digest": {
                "garageDoor": [{"channel": c, "open": 0} for c in channels]
            },
        }
    }


def network(answers: dict[str, dict]):
    """A LAN where only the named addresses are Meross devices."""

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host not in answers:
            raise httpx.ConnectError("nothing there", request=request)
        return httpx.Response(200, json=answers[host])

    return httpx.MockTransport(handler)


async def meross_probe(monkeypatch, clock, answers, values=None, neighbours=None):
    """Run the driver's probe over a pretend network.

    The sweep and the neighbour table are replaced: both are kernel
    behaviour, tested in test_discovery, and neither works on a machine
    that is not the Pi.
    """
    import garagebridge.meross.meross_door_driver as driver_module

    monkeypatch.setattr(driver_module, "detect_lan_address", lambda: "192.168.1.10")

    async def no_sweep(like_host: str) -> None:
        return None

    monkeypatch.setattr(driver_module, "provoke_arp", no_sweep)

    hosts = neighbours if neighbours is not None else list(answers)

    class Table:
        def entries(self):
            return [(host, "aa:bb:cc:dd:ee:ff") for host in hosts]

    monkeypatch.setattr(driver_module, "NeighbourTable", Table)

    transport = network(answers)
    real_client = httpx.AsyncClient

    def client(*args, **kwargs):
        return real_client(transport=transport)

    monkeypatch.setattr(driver_module.httpx, "AsyncClient", client)
    return await MerossDoorDriver(clock).probe(values or {})


async def test_an_opener_is_found_without_any_key(monkeypatch, clock):
    """A Meross device answers a well-formed envelope even when the key
    is wrong, naming itself in the header. So the search runs before any
    credential exists - find first, key afterwards."""
    found = await meross_probe(monkeypatch, clock, {
        "192.168.1.20": envelope_for(UUID_ONE, "ERROR"),
    })

    assert len(found) == 1
    assert found[0].identity == UUID_ONE
    # The row says the address and nothing else - what it cannot yet say
    # is carried by its tag and its tooltip, not by a sentence in a list.
    assert found[0].label == "192.168.1.20"
    assert found[0].detail == f"uuid {UUID_ONE}"
    # It could not prove it is a door, and does not claim to be one.
    assert found[0].confirmed is False
    assert found[0].values == {"host": "192.168.1.20", "device_uuid": UUID_ONE}


async def test_a_device_that_will_not_accept_the_key_stays_unconfirmed(
    monkeypatch, clock
):
    """It answered, so it is there and listed. It would not identify
    itself, so it cannot be chosen - the tag says which of those two
    things happened, without a sentence in the row."""
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": envelope_for(UUID_ONE, "ERROR")},
        values={"device_key": "not-the-right-key"},
    )
    assert found[0].confirmed is False
    assert found[0].label == "192.168.1.20"


async def test_a_good_key_confirms_the_door_and_fills_the_form(monkeypatch, clock):
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": envelope_for(UUID_ONE, "GETACK", doors_payload([0]))},
        values={"device_key": "the-right-key"},
    )

    assert found[0].confirmed is True
    assert found[0].values == {
        "host": "192.168.1.20", "device_uuid": UUID_ONE, "channel": 0,
    }
    assert "7.1.1" in found[0].detail


async def test_one_opener_driving_three_doors_is_three_entries(monkeypatch, clock):
    """An MSG200 drives three, and they are three separate things to add.

    They share a uuid and differ only by channel, which is why identity
    carries the channel too - otherwise adding the first would mark the
    other two as already connected and hide them.
    """
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": envelope_for(UUID_ONE, "GETACK", doors_payload([0, 1, 2]))},
        values={"device_key": "the-right-key"},
    )

    assert len(found) == 3
    assert [f.identity for f in found] == [f"{UUID_ONE}#{c}" for c in (0, 1, 2)]
    assert [f.values["channel"] for f in found] == [0, 1, 2]
    # Three rows at one address, so the address alone will not do: which
    # door is the only thing that tells them apart at a glance.
    assert "door 1" in found[0].label and "door 3" in found[2].label
    assert found[0].label.startswith("192.168.1.20")


async def test_two_openers_both_appear(monkeypatch, clock):
    found = await meross_probe(
        monkeypatch, clock,
        {
            "192.168.1.20": envelope_for(UUID_ONE, "GETACK", doors_payload([0])),
            "192.168.1.21": envelope_for(UUID_TWO, "GETACK", doors_payload([0])),
        },
        values={"device_key": "the-right-key"},
    )
    assert {f.values["host"] for f in found} == {"192.168.1.20", "192.168.1.21"}


async def test_everything_else_on_the_network_is_ignored(monkeypatch, clock):
    """A home network is mostly printers and phones. Not answering, or
    answering with something that is not a Meross envelope, is ordinary."""
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": {"this": "is not a meross device"}},
        neighbours=["192.168.1.20", "192.168.1.30", "192.168.1.31"],
    )
    assert found == []


async def test_a_meross_device_that_is_not_a_door_is_not_offered(monkeypatch, clock):
    """A smart plug on the same account answers and signs correctly. It
    is still not a garage door."""
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": envelope_for(UUID_ONE, "GETACK", {"all": {"digest": {
            "togglex": [{"channel": 0, "onoff": 1}]}}})},
        values={"device_key": "the-right-key"},
    )
    assert found == []


def test_a_saved_door_is_identified_by_uuid_and_channel(clock):
    driver = MerossDoorDriver(clock)
    assert driver.identity_of(
        {"device_uuid": UUID_ONE, "channel": 2}) == f"{UUID_ONE}#2"
    # A door saved before channels were explicit is channel 0.
    assert driver.identity_of({"device_uuid": UUID_ONE}) == f"{UUID_ONE}#0"
    # Nothing to match on is never matched.
    assert driver.identity_of({}) == ""


def test_the_search_signs_its_requests(clock):
    """An unsigned request is dropped without a reply, so there has to be
    a signature even when there is no key to make one with."""
    from garagebridge.meross.meross_door_driver import UNSIGNABLE

    built = MerossEnvelope(key=UNSIGNABLE).build("Appliance.System.All", "GET", {})
    assert built["header"]["sign"]


async def test_a_known_address_is_asked_on_its_own(monkeypatch, clock):
    """A credential arrives attached to ONE device found earlier.

    Re-sweeping the subnet with it would be slow and wrong: it would
    sign every other device's request with a credential belonging to
    one of them, and those devices are not necessarily on the same
    account.
    """
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        return httpx.Response(200, json=envelope_for(
            UUID_ONE, "GETACK", doors_payload([0])))

    import garagebridge.meross.meross_door_driver as driver_module

    async def never_swept(like_host: str) -> None:
        raise AssertionError("a known address must not trigger a sweep")

    monkeypatch.setattr(driver_module, "provoke_arp", never_swept)
    # The real class, captured before it is replaced - patching the
    # module attribute with something that calls httpx.AsyncClient would
    # call the patch.
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        driver_module.httpx, "AsyncClient",
        lambda *a, **k: real_client(transport=httpx.MockTransport(handler)))

    found = await MerossDoorDriver(clock).probe(
        {"host": "192.168.1.20", "device_key": "the-key-for-that-one"})

    assert asked == ["192.168.1.20"]
    assert found[0].values["host"] == "192.168.1.20"


async def test_the_key_a_device_was_asked_with_is_not_echoed_back(
    monkeypatch, clock
):
    """It came from the page, and a secret that round-trips is one more
    place it can be read from. The page merges its own copy back in."""
    found = await meross_probe(
        monkeypatch, clock,
        {"192.168.1.20": envelope_for(UUID_ONE, "GETACK", doors_payload([0]))},
        values={"device_key": "the-one-real-secret"},
    )
    assert "device_key" not in found[0].values


async def test_an_empty_search_says_why_it_might_be_empty(tmp_path, clock):
    """The one case where a sentence earns its space: somebody just
    asked a question and got nothing back.

    The driver supplies it, because why a search finds nothing depends
    on how that driver looks - a LAN protocol fails when the machines
    are on different networks, a cloud one when an account is wrong.
    """
    assert "same network" in MerossDoorDriver(clock).nothing_found_hint
    # And a driver with nothing useful to add says nothing.
    assert SimulatedDoorDriver(clock).nothing_found_hint == ""
