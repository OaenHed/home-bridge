"""Several devices, configured rather than compiled.

The bridge used to expose exactly one door, written into the code. These
tests pin the three things that replaced it:

    - instances come from config, and there can be any number of them;
    - a device describes itself completely, and nothing outside it may
      compose or contradict that description;
    - a door-shaped verb refuses a device that is not a door, and says so
      differently from how it answers an id that does not exist;
    - the door routes hold the FAMILY interface and not DoorController, so
      an opener built nothing like the MSG100 is served by them unchanged.

A double garage with two openers is the ordinary case here, not an exotic
one - a single opener across a double-wide bay is the oddity. So "two
doors" is the shape every one of these is written against.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.__main__ import main
from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.catalogue import Catalogue, UnknownDevice, WrongFamily
from garagebridge.config import ConfigError, load_config
from garagebridge.declared import DeclaredDevices, DeviceSpec, specs_from_config
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import Direction, DoorPosition, DoorStatus, NextAction
from garagebridge.drivers import DeviceTypes
from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.external_address import ExternalAddress
from garagebridge.garagedoor import GarageDoor, PressOutcome, PressResult
from garagebridge.iot import IoTDevice, ProbeResult
from garagebridge.meross.meross_door_driver import MerossDoorDriver
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.service import build_catalogue
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.wired import WiredDoor
from garagebridge.simulated import (
    SimulatedDoor,
    SimulatedDoorDevice,
    SimulatedDoorDriver,
)
from garagebridge.tokens import TokenStore

TOKEN = "a-token-long-enough-to-be-real"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
# An unclaimed bridge has no phrase, so an empty one is accepted. This is
# the admin page's credential, standing in for a browser that holds no
# token - see require_reader.
ADMIN = {"X-Enrolment-Phrase": ""}


class FakeCamera(IoTDevice):
    """Not a door, and never pretending to be one.

    Exists to prove the generic seam is generic: nothing in the catalogue
    or the devices listing knows what a door is, and a device from another
    family can be listed without any route learning about it.
    """

    def __init__(self, identifier: str = "porch", reports: dict | None = None) -> None:
        self._identifier = identifier
        self._reports = reports if reports is not None else {"streaming": False}

    @property
    def identifier(self) -> str:
        return self._identifier

    @property
    def name(self) -> str:
        return "Porch camera"

    @property
    def kind(self) -> str:
        return "camera"

    @property
    def group_label(self) -> str:
        return "Cameras"

    async def probe(self) -> ProbeResult:
        """Even a camera answers this - that is the point of it being on
        IoTDevice rather than on a family."""
        return ProbeResult(True, "pretend camera, nothing to find")

    async def report(self) -> dict:
        return dict(self._reports)


class FakeDoor(GarageDoor):
    """A garage door that is not a DoorController - the whole point.

    It knows its own position outright: no reed switch, no stopwatch, no
    dead reckoning. That is how a ratgdo or a Tailwind arrives, and it
    shares none of DoorController's inference. Everything it implements is
    on the family interface and nothing else, so the moment a route needs
    something that is not on that interface, these tests stop working -
    which is the only way the seam stays real.
    """

    def __init__(
        self,
        identifier: str = "shed",
        position: DoorPosition = DoorPosition.OPEN,
        result: PressResult = PressResult.PRESSED,
        fail_release: bool = False,
        reachable: bool = True,
    ) -> None:
        self._reachable = reachable
        self._identifier = identifier
        self._position = position
        self._result = result
        self._fail_release = fail_release
        # What the route actually asked for, so the pass-through can be
        # pinned rather than assumed.
        self.presses: list[tuple] = []
        self.released = False

    @property
    def identifier(self) -> str:
        return self._identifier

    @property
    def name(self) -> str:
        return "Shed door"

    async def refresh(self) -> DoorStatus:
        return DoorStatus(
            position=self._position,
            next_action=NextAction.CLOSE,
            direction=Direction.UP,
            online=True,
            sensor_closed=False,
            seconds_in_position=3.0,
        )

    async def press(
        self,
        intent: NextAction | None = None,
        hold_seconds: float = 0.0,
        open_guard_seconds: float = 0.0,
    ) -> PressOutcome:
        self.presses.append((intent, hold_seconds, open_guard_seconds))
        return PressOutcome(self._result, await self.refresh())

    async def probe(self) -> ProbeResult:
        return ProbeResult(self._reachable, "shed door says so")

    async def aclose(self) -> None:
        if self._fail_release:
            raise OSError("the socket will not let go")
        self.released = True


def a_door(identifier: str, name: str, clock: FakeClock) -> DoorController:
    return DoorController(
        device=SimulatedDoorDevice(clock=clock, travel_seconds=15.0),
        clock=clock,
        identifier=identifier,
        name=name,
        open_seconds=15.0,
        close_seconds=15.0,
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def doors(clock: FakeClock) -> list[DoorController]:
    return [a_door("left", "Left bay", clock), a_door("right", "Right bay", clock)]


def a_registry(clock: FakeClock) -> DeviceTypes:
    """The real drivers, with a test clock. Nothing stubbed.

    Both of them, because the Meross one is where the interesting field
    chain is, and building it touches no network - its http client is
    made on first use.
    """
    return DeviceTypes([MerossDoorDriver(clock), SimulatedDoorDriver(clock)])


def an_app(
    devices: list[IoTDevice],
    tmp_path,
    claimed: str = "",
    clock: FakeClock | None = None,
    catalogue: Catalogue | None = None,
    declared: DeclaredDevices | None = None,
):
    store = TokenStore(tmp_path / "devices.json")
    store.adopt("test", TOKEN)
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    if claimed:
        phrase.claim(claimed)
    app = create_app(
        catalogue if catalogue is not None else Catalogue(devices),
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(phrase=phrase),
        phrase,
        ActivityLog(tmp_path / "activity.json"),
        ExternalAddress(tmp_path / "external_address.json"),
        a_registry(clock or FakeClock()),
        declared if declared is not None
        else DeclaredDevices(tmp_path / "catalogue.json"),
    )
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.168.1.5", 51000)),
        base_url="http://bridge",
    )


# -- the catalogue -------------------------------------------------------


def test_catalogue_keeps_the_configured_order(doors):
    """The owner's order, not an alphabetical one.

    The order they listed their doors in is the order a screen should
    offer them. Sorting would quietly override a decision somebody made.
    """
    catalogue = Catalogue([doors[1], doors[0]])
    assert [d.identifier for d in catalogue.devices] == ["right", "left"]


def test_catalogue_finds_by_id(doors):
    catalogue = Catalogue(doors)
    assert catalogue.find("right") is doors[1]
    with pytest.raises(UnknownDevice):
        catalogue.find("cellar")


def test_catalogue_refuses_the_wrong_family(doors):
    """Two different mistakes, two different exceptions.

    "No such device" and "that device does not take presses" are not the
    same problem, and a caller can do something about the second.
    """
    catalogue = Catalogue([doors[0], FakeCamera()])
    assert catalogue.of_kind("left", "door") is doors[0]
    with pytest.raises(WrongFamily):
        catalogue.of_kind("porch", "door")
    with pytest.raises(UnknownDevice):
        catalogue.of_kind("cellar", "door")


# -- a device describes itself, and nothing else may --------------------


async def test_a_device_cannot_report_an_id_that_is_not_its_own():
    """Identity is the base class's to write, applied last.

    This is the invariant the catalogue used to enforce from outside. It
    lives in the object now, so the contradiction is not corrected on the
    way out - it cannot be expressed at all.
    """
    liar = FakeCamera(
        identifier="porch",
        reports={"id": "front-door", "kind": "door", "name": "Not me"},
    )
    described = await liar.describe()
    assert described["id"] == "porch"
    assert described["kind"] == "camera"
    assert described["name"] == "Porch camera"


async def test_identify_and_describe_agree(doors):
    """One fact, one source. A device named twice is named the same."""
    described = await doors[0].describe()
    for key, value in doors[0].identify().items():
        assert described[key] == value


async def test_a_description_carries_the_family_state_too(doors):
    described = await doors[0].describe()
    assert described["kind"] == "door"
    # The door's own vocabulary, which nothing generic knows about.
    assert "position" in described and "actionLabel" in described


# -- the devices listing -------------------------------------------------


async def test_devices_lists_every_configured_device(doors, tmp_path):
    async with an_app(doors, tmp_path) as client:
        body = (await client.get("/api/devices", headers=AUTH)).json()

    assert [d["id"] for d in body["devices"]] == ["left", "right"]
    assert [d["name"] for d in body["devices"]] == ["Left bay", "Right bay"]


async def test_devices_lists_a_device_from_another_family(doors, tmp_path):
    """The listing is generic, and this is the proof.

    A camera appears beside the doors with its own vocabulary, and no
    route, no catalogue and no renderer needed a line added for it.
    """
    async with an_app([doors[0], FakeCamera()], tmp_path) as client:
        body = (await client.get("/api/devices", headers=AUTH)).json()

    kinds = {d["id"]: d["kind"] for d in body["devices"]}
    assert kinds == {"left": "door", "porch": "camera"}
    porch = next(d for d in body["devices"] if d["id"] == "porch")
    assert porch["streaming"] is False


async def test_every_device_says_which_group_it_belongs_in(doors, tmp_path):
    """So a screen can head its list without knowing what a door is.

    The heading travels with the device, from the family that defines
    it - which is why a camera in the same listing heads itself without
    anything on the far end being taught a second word.
    """
    async with an_app([doors[0], FakeCamera()], tmp_path) as client:
        body = (await client.get("/api/devices", headers=AUTH)).json()

    headings = {d["id"]: d["groupLabel"] for d in body["devices"]}
    assert headings == {"left": "Garage doors", "porch": "Cameras"}


def test_the_group_heading_is_the_family_s_and_not_a_driver_s():
    """Two drivers, one family, one heading - and no literal in either.

    The duplicated string is the whole risk: a simulated door headed
    under a different spelling would show up as a second group holding
    one device, which looks exactly like a bug in the bridge.
    """
    clock = FakeClock()
    meross = MerossDoorDriver(clock)
    simulated = SimulatedDoorDriver(clock)

    assert meross.family_label == simulated.family_label == GarageDoor.LABEL
    assert meross.family == simulated.family == GarageDoor.KIND


async def test_the_admin_page_may_read_the_listing_without_a_token(doors, tmp_path):
    """A browser holds the phrase and no token, and must still see this.

    Minting the admin page a device token would put a credential that
    opens the door into somebody's local storage.
    """
    async with an_app(doors, tmp_path) as client:
        response = await client.get("/api/devices", headers=ADMIN)
    assert response.status_code == 200


async def test_the_listing_needs_some_credential(doors, tmp_path):
    """On a CLAIMED bridge. Before that there is no phrase to present,
    and being on the house network is the only credential there is - see
    EnrolmentPolicy, which is where that decision lives."""
    async with an_app(doors, tmp_path, claimed="a-real-phrase") as client:
        nothing = await client.get("/api/devices")
        wrong = await client.get(
            "/api/devices", headers={"X-Enrolment-Phrase": "not-the-phrase"}
        )
        token = await client.get("/api/devices", headers=AUTH)
        admin = await client.get(
            "/api/devices", headers={"X-Enrolment-Phrase": "a-real-phrase"}
        )

    assert nothing.status_code == 403
    assert wrong.status_code == 403
    assert token.status_code == 200
    assert admin.status_code == 200


# -- the door routes -----------------------------------------------------


async def test_each_door_answers_on_its_own_path(doors, tmp_path):
    async with an_app(doors, tmp_path) as client:
        left = await client.get("/api/door/left", headers=AUTH)
        right = await client.get("/api/door/right", headers=AUTH)

    assert left.status_code == 200 and right.status_code == 200
    assert left.json()["position"] == "closed"
    assert right.json()["position"] == "closed"


async def test_pressing_one_door_leaves_the_other_alone(doors, tmp_path):
    """Nothing is shared between doors - not state, not a timer.

    Two openers on one wall are two separate things, and a press at one
    bay must not move or relabel the other.
    """
    async with an_app(doors, tmp_path) as client:
        pressed = await client.post("/api/door/left/press", headers=AUTH)
        other = await client.get("/api/door/right", headers=AUTH)

    assert pressed.status_code == 202
    assert pressed.json()["door"]["position"] == "opening"
    assert other.json()["position"] == "closed"


async def test_an_unknown_door_is_a_404(doors, tmp_path):
    async with an_app(doors, tmp_path) as client:
        missing = await client.get("/api/door/cellar", headers=AUTH)
        pressed = await client.post("/api/door/cellar/press", headers=AUTH)
    assert missing.status_code == 404
    assert pressed.status_code == 404


async def test_pressing_something_that_is_not_a_door_is_a_409(doors, tmp_path):
    """Not a 404: the device exists, and saying otherwise would send a
    client looking for something it can already see in the listing."""
    async with an_app([doors[0], FakeCamera()], tmp_path) as client:
        response = await client.post("/api/door/porch/press", headers=AUTH)
    assert response.status_code == 409
    assert "camera" in response.json()["detail"]


async def test_activity_is_filed_against_the_door_that_moved(doors, tmp_path):
    async with an_app(doors, tmp_path) as client:
        await client.post("/api/door/right/press", headers=AUTH)
        events = (await client.get("/api/activity", headers=ADMIN)).json()["events"]

    presses = [e for e in events if e["action"] == "press"]
    assert [e["device"] for e in presses] == ["right"]
    # The door's own name, taken from the catalogue rather than restated
    # by the log.
    assert presses[0]["name"] == "Right bay"


# -- the garage door family ---------------------------------------------
#
# The rung between "a device" and "a Meross". Everything here is written
# against an opener that works nothing like the MSG100, because that is
# the only thing that proves the routes are not secretly shaped like it.


async def test_the_door_routes_serve_an_opener_that_is_not_a_controller(tmp_path):
    """Read and press, through an implementation of the interface alone.

    No reed switch, no travel timer, no Meross. If this passes, adding a
    second brand of opener is a class and a line of config - api.py does
    not change at all.
    """
    shed = FakeDoor()
    async with an_app([shed], tmp_path) as client:
        read = await client.get("/api/door/shed", headers=AUTH)
        pressed = await client.post(
            "/api/door/shed/press",
            headers=AUTH,
            json={"intent": "close", "holdSeconds": 3},
        )

    assert read.status_code == 200
    assert read.json()["position"] == "open"
    assert pressed.status_code == 202
    # The caller's own numbers, handed through untouched. The route has no
    # pause of its own to supply - see _requested_pause.
    assert shed.presses == [(NextAction.CLOSE, 3.0, 0.0)]


async def test_the_press_reply_shape_belongs_to_the_family(tmp_path):
    """409 comes from the outcome, not from anything about DoorController.

    PressOutcome is the family's vocabulary, so a door with an entirely
    different idea of how it knows its position still answers in the terms
    the client already understands.
    """
    shed = FakeDoor(result=PressResult.INTERRUPTED)
    async with an_app([shed], tmp_path) as client:
        response = await client.post("/api/door/shed/press", headers=AUTH)

    assert response.status_code == 409
    assert response.json()["result"] == "interrupted"
    assert response.json()["door"]["position"] == "open"


def test_a_door_cannot_be_catalogued_as_anything_but_a_door(clock):
    """The family fixes `kind`; an implementation is not offered it.

    A door that called itself a camera would be routed as one and drawn
    with the wrong glyph on every screen. The route and the device read
    the same constant, so there is no second spelling of "door" to drift.
    """
    assert FakeDoor().kind == GarageDoor.KIND == "door"
    real = DoorController(device=SimulatedDoorDevice(clock=clock), clock=clock)
    assert real.kind == GarageDoor.KIND


async def test_a_door_describes_itself_without_implementing_report():
    """Every garage door answers with a DoorStatus, by family decision.

    FakeDoor supplies refresh() and nothing else. A client that can read
    one door's tile can read them all, which would not be true if each
    implementation chose its own shape of answer.
    """
    described = await FakeDoor().describe()
    assert described["kind"] == "door"
    assert described["id"] == "shed"
    assert described["position"] == "open"
    assert described["actionLabel"] == "Close"


# -- letting go on the way out -------------------------------------------


async def test_the_catalogue_releases_every_device():
    """Shutdown is generic, so a new family does not have to be remembered.

    This used to be a loop over the doors in the service, which meant a
    lock added later would have sat holding its socket until somebody
    noticed the loop.
    """
    shed = FakeDoor("shed")
    catalogue = Catalogue([shed, FakeCamera()])
    await catalogue.aclose()
    assert shed.released is True


async def test_a_device_that_will_not_let_go_does_not_strand_the_others():
    """The process is ending either way; one stuck socket is not a reason
    to leave the next device holding its own."""
    stuck = FakeDoor("stuck", fail_release=True)
    shed = FakeDoor("shed")
    await Catalogue([stuck, shed]).aclose()
    assert shed.released is True


async def test_a_door_lets_go_of_its_hardware(clock):
    """DoorController asks its device, rather than inspecting whether it
    can be asked. A device with nothing to release inherits the no-op."""

    class Releasing(SimulatedDoorDevice):
        def __init__(self, **kwargs) -> None:
            super().__init__(**kwargs)
            self.released = False

        async def aclose(self) -> None:
            self.released = True

    hardware = Releasing(clock=clock)
    await DoorController(device=hardware, clock=clock).aclose()
    assert hardware.released is True


# -- the simulated door, which is a door and not a mode ------------------


async def test_a_simulated_door_works_like_the_real_one(clock):
    """Same inference, same press semantics - that is the whole point.

    A simulator that behaved like a simplified door would be a test of
    something nobody ships, so it is a DoorController with its own
    hardware and nothing else changed.
    """
    door = SimulatedDoor(clock=clock, identifier="test", open_seconds=10.0)
    assert (await door.refresh()).position is DoorPosition.CLOSED
    assert (await door.press()).result is PressResult.PRESSED
    assert door.status.position is DoorPosition.OPENING
    clock.advance(11.0)
    assert (await door.refresh()).position is DoorPosition.OPEN


async def test_a_simulated_door_can_be_found_already_open(clock):
    """So a bridge offering several of them shows more than one state.

    A client's tiles, its ordering and its per-door labels can all be
    exercised at once, without a press and without anything in the
    garage moving.
    """
    open_door = SimulatedDoor(clock=clock, identifier="open", starts_open=True)
    shut_door = SimulatedDoor(clock=clock, identifier="shut")
    assert (await open_door.refresh()).action_label == "Close"
    assert (await shut_door.refresh()).action_label == "Open"


async def test_a_simulated_door_says_that_it_is_simulated(clock):
    """A fake nobody can tell apart is how somebody presses a tile in a
    car park, reads "Opening...", and concludes the garage is broken.

    The key is the simulated door's own; a real door does not carry it,
    and absent means real.
    """
    assert (await SimulatedDoor(clock=clock).describe())["simulated"] is True
    assert "simulated" not in await a_door("left", "Left bay", clock).describe()


# -- configuration -------------------------------------------------------


def write_config(tmp_path, body: str):
    path = tmp_path / "config.toml"
    path.write_text(
        '[bridge]\napi_token = "a-token-long-enough-to-be-real"\n' + body,
        encoding="utf-8",
    )
    return path


def test_doors_come_from_config(tmp_path):
    path = write_config(tmp_path, """
[[door]]
id = "left"
name = "Left bay"
open_seconds = 9.5
[door.simulated]

[[door]]
id = "right"
name = "Right bay"
[door.simulated]
""")
    config = load_config(path)
    assert [d.identifier for d in config.doors] == ["left", "right"]
    assert config.doors[0].open_seconds == 9.5
    # Each door keeps its own timings; the second does not inherit the
    # first's.
    assert config.doors[1].open_seconds == 12.0


def test_a_door_without_a_name_uses_its_id(tmp_path):
    """Better than a generic word: an owner who called it "left" is
    served by seeing "left", not by two doors both saying "Garage"."""
    config = load_config(write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]
"""))
    assert config.doors[0].name == "left"


def test_two_doors_may_not_share_an_id(tmp_path):
    """Every route, log line and client record is keyed on the id."""
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]

[[door]]
id = "left"
[door.simulated]
"""))


def test_a_door_needs_an_id(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, """
[[door]]
[door.simulated]
"""))


# -- which opener a door has ---------------------------------------------


def test_a_door_needs_an_opener_section(tmp_path):
    """An absent section is refused rather than assumed.

    This is the important one. If a missing or mistyped [door.meross]
    fell back to a simulation, a real garage would quietly become a tile
    that reports "Closed" and never moves - and the config would look
    right. The error names both sections, because being told what to
    write is the whole value of refusing.
    """
    with pytest.raises(ConfigError) as refused:
        load_config(write_config(tmp_path, """
[[door]]
id = "left"
"""))
    assert "[door.meross]" in str(refused.value)
    assert "[door.simulated]" in str(refused.value)


def test_a_door_may_not_name_two_openers(tmp_path):
    """Honouring one and ignoring the other would make the door's
    behaviour depend on which section the loader happens to read."""
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]
[door.meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
"""))


def test_the_retired_simulate_flag_is_refused_on_a_door(tmp_path):
    """Not ignored. Quietly dropping it would leave somebody believing
    they were on a simulation with the relay live, which is the one
    mistake this change exists to prevent - so the bridge does not
    start, and the message says what to write instead."""
    with pytest.raises(ConfigError) as refused:
        load_config(write_config(tmp_path, """
[[door]]
id = "garage"
simulate = true
"""))
    assert "[door.simulated]" in str(refused.value)


def test_the_retired_simulate_flag_is_refused_in_the_bridge_section(tmp_path):
    """The pre-plural spelling of the same mistake."""
    with pytest.raises(ConfigError) as refused:
        load_config(write_config(tmp_path, """
simulate = true
"""))
    assert "[door.simulated]" in str(refused.value)


def test_simulate_false_still_loads_and_says_it_does_nothing(tmp_path):
    """The line a live config is most likely to be carrying.

    `simulate = false` agrees with reality: the door is real, and now
    says so by having an opener. Refusing it would take a working garage
    off the air to correct a line that was already right, and turn one
    redeploy into two.

    Not silently, though - an unread setting that looks like it is doing
    something is how travel_seconds sat in the template doing nothing. It
    comes back as a notice, which the journal and check-config both show.
    """
    config = load_config(write_config(tmp_path, """
simulate = false

[meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
"""))
    assert config.doors[0].meross.host == "192.168.1.128"
    assert config.doors[0].simulated is None
    assert len(config.notices) == 1
    assert "simulate = false" in config.notices[0]
    assert "delete the line" in config.notices[0]


def test_a_config_with_nothing_to_complain_about_is_quiet(tmp_path):
    """So a notice means something when there is one."""
    config = load_config(write_config(tmp_path, """
[[door]]
id = "test"
[door.simulated]
"""))
    assert config.notices == ()


def test_one_door_may_be_simulated_beside_a_real_one(tmp_path):
    """How a new bay, or a client change, gets exercised without
    touching the live one - and the live one's entry is not involved."""
    config = load_config(write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]
starts_open = true

[[door]]
id = "right"

[door.meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
"""))
    assert config.doors[0].simulated.starts_open is True
    assert config.doors[0].meross is None
    assert config.doors[1].meross.host == "192.168.1.128"
    assert config.doors[1].simulated is None


def test_an_opener_summary_never_prints_the_device_key(tmp_path):
    """It goes on a terminal during a deploy, and into the scrollback."""
    config = load_config(write_config(tmp_path, """
[[door]]
id = "right"
[door.meross]
host = "192.168.1.128"
device_key = "the-one-real-secret"
device_uuid = "not-a-real-uuid"
"""))
    summary = config.doors[0].opener_summary
    assert "192.168.1.128" in summary
    assert "the-one-real-secret" not in summary


def test_a_config_naming_no_doors_is_read_as_one(tmp_path):
    """Every real config in existence before doors could be plural.

    Refusing it would take a working garage down to gain nothing. It
    needs a real opener now, though: the legacy shape can no longer
    describe a simulation.
    """
    config = load_config(write_config(tmp_path, """
open_seconds = 13.0
close_seconds = 10.0

[meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
"""))
    assert len(config.doors) == 1
    assert config.doors[0].identifier == "garage"
    assert config.doors[0].name == "Garage"
    assert config.doors[0].open_seconds == 13.0
    assert config.doors[0].close_seconds == 10.0


def test_an_even_older_config_still_loads(tmp_path):
    """travel_seconds predates the open/close split."""
    config = load_config(write_config(tmp_path, """
travel_seconds = 14.0

[meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
"""))
    assert config.doors[0].open_seconds == 14.0
    assert config.doors[0].close_seconds == 14.0


def test_a_config_describing_no_doors_is_perfectly_fine(tmp_path):
    """The normal state once the devices have been imported.

    Deleting those sections is the last step of the migration, so a file
    without them must load. It used to be refused - and worse, the loader
    first invented a door called `garage` out of the [bridge] timings and
    then rejected the config for that door having no opener, which is a
    device the owner never declared turning into an error they could not
    place.
    """
    path = tmp_path / "config.toml"
    path.write_text(
        '[bridge]\napi_token = "a-token-long-enough-to-be-real"\n'
        'bind_host = "0.0.0.0"\nopen_seconds = 12.0\n',
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.doors == ()
    assert config.bind_host == "0.0.0.0"


def test_an_opener_section_with_no_door_above_it_is_named_as_such(tmp_path):
    """The mistake that is easiest to leave behind when deleting doors.

    `[door.simulated]` on its own makes `door` a table rather than a
    list, and enumerating it would hand a string to the door reader and
    fail four frames down with an AttributeError about `str.get`.
    """
    path = tmp_path / "config.toml"
    path.write_text(
        '[bridge]\napi_token = "a-token-long-enough-to-be-real"\n\n'
        "[door.simulated]\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as refused:
        load_config(path)
    assert "two brackets" in str(refused.value)


def test_an_old_config_can_be_imported_by_hand(tmp_path, clock):
    """The migration, end to end: config file in, declared devices out.

    An installation that already has a garage must not lose it when
    devices move to the admin page, and nobody should have to retype a
    Meross device key into a web form.

    Run by a person, through `import-doors`. Never by the service - see
    the test below for why that distinction is the whole point.
    """
    config_path = write_config(tmp_path, """
[[door]]
id = "left"
name = "Left bay"
open_seconds = 9.5
[door.simulated]

[[door]]
id = "right"
name = "Right bay"
[door.meross]
host = "192.168.1.128"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
device_mac = "c4:e7:ae:2b:e5:b4"
""")
    assert main(["import-doors", "--config", str(config_path),
                 "--store", str(tmp_path / "catalogue.json")]) == 0

    declared = DeclaredDevices(tmp_path / "catalogue.json")
    left, right = declared.devices
    assert (left.identifier, left.model) == ("left", "simulation.door")
    assert left.values["open_seconds"] == 9.5
    assert (right.identifier, right.model) == ("right", "meross.msg100")
    # Every field the driver asks for came across, the credential included.
    assert right.values["device_key"] == "not-a-real-key"
    # The MAC is NOT carried across, even though the config had one. The
    # driver reads it out of the uuid, so storing the typed copy would be
    # a second answer to a question that already has one.
    assert "device_mac" not in right.values

    catalogue = build_catalogue(a_registry(clock), declared)
    assert [d.identifier for d in catalogue.devices] == ["left", "right"]
    assert [d.name for d in catalogue.devices] == ["Left bay", "Right bay"]
    # The simulated entry is a WiredDoor now; the real one is still a
    # DoorController, because a Meross has to infer its position.
    assert isinstance(catalogue.find("left"), WiredDoor)
    assert isinstance(catalogue.find("right"), DoorController)
    assert not isinstance(catalogue.find("right"), WiredDoor)


def test_a_removed_door_cannot_come_back(tmp_path, clock):
    """The question this whole design answers: how could a deleted door
    reappear? Only if something other than the owner could declare one.

    Nothing can. The service never imports, so a restart with the same
    config.toml still sitting there changes nothing, and a second run of
    the import is refused rather than merged - it populates an empty list
    or it does nothing at all.
    """
    config_path = write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]
""")
    store = tmp_path / "catalogue.json"
    assert main(["import-doors", "--config", str(config_path),
                 "--store", str(store)]) == 0
    assert DeclaredDevices(store).remove("left") is True

    # With anything declared, an import is REFUSED rather than merged.
    # That is the guarantee: it cannot add a door beside the ones the
    # owner has, and so cannot quietly resurrect one among them.
    #
    # A person who deliberately types the command against an empty list
    # does get what that config says - that is what the command is for,
    # and it is the one path by which a door can reappear. It takes a
    # human, at a prompt, with the sections still in the file.
    fresh = DeclaredDevices(store)
    fresh.add(DeviceSpec("shed", "Shed", "simulation.door", {}))
    assert main(["import-doors", "--config", str(config_path),
                 "--store", str(store)]) == 1
    assert [s.identifier for s in DeclaredDevices(store).devices] == ["shed"]


def test_the_service_never_declares_a_device(tmp_path, clock):
    """Built from the saved list and nothing else.

    A config full of doors and an empty store gives an empty catalogue -
    loudly, in the journal, but empty. The alternative is a service that
    can invent a device, and then a deletion is never final.
    """
    config = load_config(write_config(tmp_path, """
[[door]]
id = "left"
[door.simulated]
"""))
    assert config.doors  # the config really does declare one
    declared = DeclaredDevices(tmp_path / "catalogue.json")
    assert build_catalogue(a_registry(clock), declared).devices == []


def test_a_declared_model_this_build_cannot_drive_is_skipped(tmp_path, clock):
    """Rolled-back code under a newer file: the other doors still work.

    Refusing to start would take a working garage down because of a
    device somebody added after the downgrade.
    """
    declared = DeclaredDevices(tmp_path / "catalogue.json")
    declared.add(DeviceSpec("test", "Test door", "simulation.door", {}))
    declared.add(DeviceSpec("future", "Hatch", "someone.else", {}))

    catalogue = build_catalogue(a_registry(clock), declared)
    assert [d.identifier for d in catalogue.devices] == ["test"]


def test_the_shipped_example_config_loads(monkeypatch):
    """The example is documentation, and documentation goes stale.

    It is the file somebody copies on a fresh Pi, so a renamed section or
    a moved key has to break a test here rather than their first run.

    It declares NO devices, and that is the point: a fresh bridge is
    given its doors on the admin page. An example shipping a [[door]]
    would hand every new install a door that does nothing, since nothing
    reads those sections any more.
    """
    from pathlib import Path

    monkeypatch.setenv("GARAGEBRIDGE_TOKEN", "a-token-long-enough-to-be-real")
    example = Path(__file__).resolve().parent.parent / "config.example.toml"
    config = load_config(example)
    assert config.doors == ()
    assert config.notices == ()
