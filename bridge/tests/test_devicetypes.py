"""Declaring a device: the fields, the registry, and the saved list.

The claim this all rests on is that nothing outside a driver knows what a
device needs told. These tests are written to fail if that stops being
true - by asking the registry what it offers and checking the answer came
from the drivers, never from a list kept anywhere else.
"""

from __future__ import annotations

import json
import os

import pytest
from conftest import FakeClock

from garagebridge.declared import (
    DeclarationError,
    DeclaredDevices,
    DeviceSpec,
    DuplicateDevice,
)
from garagebridge.drivers import DeviceTypes, UnknownModel
from garagebridge.fields import (
    BOOLEAN,
    INTEGER,
    NUMBER,
    SECRET,
    Field,
    FieldError,
    FieldSet,
    named,
)
from garagebridge.meross.meross_door_driver import (
    MSG100_FIELDS,
    MerossDoorDriver,
    mac_from_uuid,
)
from garagebridge.wired import WiredDoor
from garagebridge.simulated import (
    SIMULATED_DOOR_FIELDS,
    SimulatedDoorDriver,
)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def types(clock: FakeClock) -> DeviceTypes:
    return DeviceTypes([MerossDoorDriver(clock), SimulatedDoorDriver(clock)])


# -- fields accumulate down a chain of any depth -------------------------


def test_fields_run_parent_first():
    """Which is also the order to ask: what is it called, then the wiring.

    Reversed, a dialog opens with a device key above the name.
    """
    top = FieldSet((Field("name", "Name"),))
    middle = top.extend(Field("open_seconds", "Opens in", kind=NUMBER))
    bottom = middle.extend(Field("host", "Host"))
    assert [f.name for f in bottom.fields] == ["name", "open_seconds", "host"]


def test_a_chain_can_be_any_depth():
    """A brand sharing credentials between two products would add a level
    in the middle, and nothing above or below it would change."""
    chain = FieldSet((Field("a", "A"),))
    for letter in "bcde":
        chain = chain.extend(Field(letter, letter.upper()))
    assert [f.name for f in chain.fields] == ["a", "b", "c", "d", "e"]


def test_a_child_replaces_a_parent_field_in_place():
    """How a slow door model declares a different default without
    restating the rest - and without the dialog drawing the question
    twice, with the second answer quietly winning."""
    parent = FieldSet((Field("name", "Name"), Field("open_seconds", "Opens", kind=NUMBER, default=12.0)))
    child = parent.extend(named(parent.fields[1], default=18.0))
    assert [f.name for f in child.fields] == ["name", "open_seconds"]
    assert child.fields[1].default == 18.0


# -- a field validates its own value -------------------------------------


def test_a_required_field_refuses_an_empty_box():
    """An untouched HTML input arrives as "", so empty has to mean absent
    or every optional field would be mandatory in practice."""
    with pytest.raises(FieldError) as refused:
        Field("host", "Host").read("   ")
    assert refused.value.name == "host"


def test_an_optional_field_falls_back_to_its_default():
    assert Field("channel", "Channel", kind=INTEGER, required=False, default=0).read(None) == 0


def test_a_required_field_with_a_default_uses_it_when_absent():
    """A default IS an answer, so absence is not a gap.

    It is also what the page submits - the box is rendered holding it -
    and a field the form can always satisfy but a direct caller cannot
    is a trap for whoever automates this later.
    """
    assert Field("open_seconds", "Opens in", kind=NUMBER, default=12.0).read("") == 12.0


def test_a_required_field_with_no_default_still_refuses_absence():
    with pytest.raises(FieldError):
        Field("host", "Host").read(None)


def test_a_whole_number_field_refuses_a_fraction():
    with pytest.raises(FieldError):
        Field("channel", "Channel", kind=INTEGER).read(1.5)


def test_a_number_field_refuses_a_boolean():
    """In Python True is an int, and would otherwise read as channel 1."""
    with pytest.raises(FieldError):
        Field("channel", "Channel", kind=INTEGER).read(True)


def test_a_boolean_field_reads_what_a_form_actually_sends():
    field = Field("starts_open", "Starts open", kind=BOOLEAN, required=False)
    assert field.read("true") is True
    assert field.read("off") is False
    assert field.read(True) is True


def test_values_nobody_declared_are_dropped():
    """A page out of step with the bridge must not be able to save a
    setting no code reads - which is how travel_seconds sat in a config
    file for weeks doing nothing."""
    fields = FieldSet((Field("host", "Host"),))
    assert fields.read({"host": "a", "nonsense": "b"}) == {"host": "a"}


def test_a_secret_is_declared_as_one_and_strippable():
    key = next(f for f in MSG100_FIELDS.fields if f.name == "device_key")
    assert key.kind == SECRET and key.secret is True
    stripped = MSG100_FIELDS.without_secrets(
        {"host": "192.0.2.1", "device_key": "the-real-one"}
    )
    assert stripped == {"host": "192.0.2.1"}


def test_a_secret_field_offers_no_placeholder():
    """An example of a 32-character key would only look copyable."""
    key = next(f for f in MSG100_FIELDS.fields if f.name == "device_key")
    assert key.placeholder == ""
    assert "placeholder" not in key.as_json()


def test_nothing_identifying_is_offered_as_an_example():
    """A device being ADDED is one nobody here has seen.

    The uuid and MAC placeholders were fragments of a real unit's
    identity - its first ten uuid characters, its first four MAC octets -
    dressed as generic examples. They are not examples of anything, and
    the device being added is a different one.
    """
    identifying = {"device_uuid", "device_key", "device_mac"}
    for field in MSG100_FIELDS.fields:
        if field.name in identifying:
            assert field.placeholder == "", field.name


def test_the_door_timings_offer_no_example_either():
    """"12.5" was one door in one garage. Ghost text that looks like an
    answer gets copied, which is the same mistake as a default."""
    for name in ("open_seconds", "close_seconds"):
        field = next(f for f in MSG100_FIELDS.fields if f.name == name)
        assert field.placeholder == ""
        assert field.default is None
        assert field.help, "it should say where the answer comes from"


def test_the_mac_is_read_out_of_the_uuid():
    """So nobody is asked for something the uuid already carries."""
    assert mac_from_uuid("0123456789abcdef0123aabbccddeeff") == "aa:bb:cc:dd:ee:ff"
    assert mac_from_uuid("ABCDEF012345") == "ab:cd:ef:01:23:45"


def test_a_uuid_that_yields_no_mac_is_not_guessed_at():
    """The thin evidence is one unit, so it fails to nothing rather than
    to something: no MAC means the configured address stands, which is
    how a door with a blank MAC always behaved."""
    assert mac_from_uuid("too-short") == ""
    assert mac_from_uuid("zzzzzzzzzzzz") == ""
    assert mac_from_uuid("") == ""


def test_a_meross_door_no_longer_asks_for_a_mac():
    assert "device_mac" not in [f.name for f in MSG100_FIELDS.fields]


# -- the registry, and the three dropdowns derived from it ---------------


def test_the_offer_is_grouped_type_then_manufacturer_then_model(types):
    offered = types.as_json()["types"]
    assert [entry["label"] for entry in offered] == ["Garage Door"]
    makers = offered[0]["manufacturers"]
    assert [maker["name"] for maker in makers] == ["Meross", "Simulation"]
    assert [m["label"] for m in makers[0]["models"]] == ["MSG100"]
    assert [m["label"] for m in makers[1]["models"]] == ["Simulated door"]


def test_only_families_with_a_driver_are_offered(types):
    """There is no door lock, so the dialog must not offer one.

    A dropdown entry with nothing behind it leads somebody through three
    selections to a dead end.
    """
    families = {entry["family"] for entry in types.as_json()["types"]}
    assert families == {"door"}


def test_each_model_carries_its_own_field_list(types):
    models = {
        model["model"]: model["fields"]
        for entry in types.as_json()["types"]
        for maker in entry["manufacturers"]
        for model in maker["models"]
    }
    meross = [f["name"] for f in models["meross.msg100"]]
    simulated = [f["name"] for f in models["simulation.door"]]
    # Shared, because they are facts about a door rather than a product.
    for common in ("name", "open_seconds", "close_seconds"):
        assert common in meross and common in simulated
    # Each product's own, and only its own.
    assert "device_key" in meross and "device_key" not in simulated
    assert "starts_open" in simulated and "starts_open" not in meross


def test_a_model_the_build_does_not_have_is_named_as_such(types):
    with pytest.raises(UnknownModel):
        types.driver_for("ratgdo.v25")


def test_two_drivers_may_not_claim_one_model_key(clock):
    """Which one won would depend on the order they were listed."""
    with pytest.raises(ValueError):
        DeviceTypes([SimulatedDoorDriver(clock), SimulatedDoorDriver(clock)])


def test_a_driver_builds_what_it_declared(types, clock):
    """The values go through the driver's own fields and come out as a
    live device - the one path from a web form to something pressable."""
    driver = types.driver_for("simulation.door")
    values = driver.fields.read(
        {"name": "Shed", "open_seconds": 8, "close_seconds": 8, "starts_open": "true"}
    )
    name = values.pop("name")
    device = types.build(DeviceSpec("shed", name, driver.model_key, values))
    # A WIRED door over simulated pins. The simulated MSG100 is still
    # in the tree but nothing offers it to an owner any more - see
    # SimulatedDoorDriver.build.
    assert isinstance(device, WiredDoor)
    assert device.identifier == "shed" and device.name == "Shed"
    assert device.kind == driver.family


# -- the saved list ------------------------------------------------------


def a_spec(identifier="test", name="Test door") -> DeviceSpec:
    return DeviceSpec(identifier, name, "simulation.door", {"open_seconds": 9.0})


def test_devices_survive_a_restart(tmp_path):
    path = tmp_path / "catalogue.json"
    DeclaredDevices(path).add(a_spec())
    assert [s.identifier for s in DeclaredDevices(path).devices] == ["test"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes; the Pi is the target")
def test_the_file_is_not_readable_by_anybody_else(tmp_path):
    """It holds a Meross device key.

    Skipped on Windows rather than asserted loosely: a test that passes
    by checking something weaker than its name claims is worse than one
    that says it did not run.
    """
    path = tmp_path / "catalogue.json"
    DeclaredDevices(path).add(a_spec())
    assert path.stat().st_mode & 0o077 == 0


def test_an_id_is_derived_from_the_name(tmp_path):
    store = DeclaredDevices(tmp_path / "catalogue.json")
    assert store.identifier_for("Left bay") == "left-bay"
    assert store.identifier_for("  The Garage!  ") == "the-garage"


def test_a_taken_id_is_numbered_rather_than_refused(tmp_path):
    """Two doors both called Garage is a thing people do, and refusing
    makes them invent a name they did not want."""
    store = DeclaredDevices(tmp_path / "catalogue.json")
    store.add(DeviceSpec(store.identifier_for("Garage"), "Garage", "simulation.door", {}))
    assert store.identifier_for("Garage") == "garage-2"


def test_an_unusable_name_still_yields_an_id(tmp_path):
    store = DeclaredDevices(tmp_path / "catalogue.json")
    assert store.identifier_for("!!") == "device"


def test_the_bridge_s_own_id_is_not_available(tmp_path):
    """The log files its own events against "bridge", and a door with
    that id would be indistinguishable from them."""
    store = DeclaredDevices(tmp_path / "catalogue.json")
    assert store.identifier_for("Bridge") == "bridge-2"
    with pytest.raises(DuplicateDevice):
        store.add(DeviceSpec("bridge", "Bridge", "simulation.door", {}))


def test_two_devices_may_not_share_an_id(tmp_path):
    store = DeclaredDevices(tmp_path / "catalogue.json")
    store.add(a_spec())
    with pytest.raises(DuplicateDevice):
        store.add(a_spec())


def test_removing_something_that_is_not_there_is_not_an_error(tmp_path):
    assert DeclaredDevices(tmp_path / "catalogue.json").remove("nope") is False


def test_a_corrupt_file_is_fatal_rather_than_quietly_empty(tmp_path):
    """The opposite of the activity log's rule, and deliberately.

    A log that cannot be read costs history. A device list that cannot be
    read costs the garage - silently, because a bridge with no doors
    starts perfectly happily and then 404s everything.
    """
    path = tmp_path / "catalogue.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(DeclarationError):
        DeclaredDevices(path)


def test_a_file_with_two_of_one_id_is_refused(tmp_path):
    path = tmp_path / "catalogue.json"
    path.write_text(
        json.dumps(
            {
                "devices": [
                    {"id": "a", "name": "A", "model": "simulation.door", "values": {}},
                    {"id": "a", "name": "B", "model": "simulation.door", "values": {}},
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(DeclarationError):
        DeclaredDevices(path)


# -- what a search needs before its results can be used ------------------


def test_the_account_key_is_what_a_meross_result_needs():
    """Not what the SEARCH needs - devices answer without one. What a
    found device needs before it can be picked, because without a key it
    can only say that something is there."""
    assert MSG100_FIELDS.missing_for_probe({}) == ("device_key",)
    assert MSG100_FIELDS.missing_for_probe({"device_key": "k"}) == ()


def test_an_untouched_box_is_not_an_answer():
    """A form sends "" for a box nobody typed in, and whitespace for one
    somebody leaned on."""
    assert MSG100_FIELDS.missing_for_probe({"device_key": "   "}) == ("device_key",)


def test_a_model_needing_nothing_has_nothing_missing():
    assert SIMULATED_DOOR_FIELDS.missing_for_probe({}) == ()


def test_the_requirement_is_declared_on_the_field_itself():
    """So the rule lives with the credential, and the page learns it by
    asking rather than by knowing what Meross is."""
    key = next(f for f in MSG100_FIELDS.fields if f.name == "device_key")
    assert key.needed_to_probe is True
    assert key.as_json()["neededToProbe"] is True
    # And nothing else claims it.
    assert [f.name for f in MSG100_FIELDS.fields if f.needed_to_probe] == ["device_key"]


# -- what a search establishes, as opposed to what you decide ------------


def test_the_hardware_facts_are_marked_as_discovered():
    """Address, serial and channel come from the device answering. A
    hand-typed uuid is thirty-two characters of chances to be wrong."""
    discovered = [f.name for f in MSG100_FIELDS.fields if f.discovered]
    assert discovered == ["host", "device_uuid", "channel"]


def test_the_decisions_are_not():
    """What to call it and how long it takes are nobody's to discover -
    they stay at the top of the form, typed."""
    for name in ("name", "open_seconds", "close_seconds", "device_key"):
        field = next(f for f in MSG100_FIELDS.fields if f.name == name)
        assert field.discovered is False, name


def test_a_simulated_door_discovers_nothing():
    """There is no hardware to establish anything about."""
    assert [f.name for f in SIMULATED_DOOR_FIELDS.fields if f.discovered] == []
