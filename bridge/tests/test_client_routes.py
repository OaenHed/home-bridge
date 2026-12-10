"""The paths the car app asks for, against the paths this bridge declares.

**Why this test exists, specifically.** The bridge's routes were
reorganised when it learned to hold more than one device: `/api/devices`
stopped meaning "mint me a token" and started meaning "add a garage
door", and enrolment moved to `/api/clients`. The car app went on calling
the old path. Nothing failed to compile, no test went red, and the
symptom - every enrolment refused - pointed at the network rather than at
a renamed route. It took a day to find.

The contract is one-directional and that is the point: the CLIENT names
what it needs and the BRIDGE must still offer it. Renaming a route here
breaks this test immediately, by name, on the machine doing the renaming
- rather than on a phone, later, as something that looks like a wifi
problem.

**What it does not check.** The method, the body, the status codes.
Those are covered by the bridge's own route tests and by the client's
MockWebServer tests; the thing that was missing, and the thing nothing
else can see, is whether the two halves agree the path exists at all.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from conftest import FakeClock

from garagebridge.activity import ActivityLog
from garagebridge.api import create_app
from garagebridge.catalogue import Catalogue
from garagebridge.declared import DeclaredDevices
from garagebridge.drivers import DeviceTypes
from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.external_address import ExternalAddress
from garagebridge.meross.meross_door_driver import MerossDoorDriver
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.simulated import SimulatedDoorDriver
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.tokens import TokenStore

# Where the Kotlin side keeps its templates. One file, deliberately -
# see BridgeRoutes.kt, which exists so that this test has something to
# read and so that a path is never again a literal at a call site.
ROUTES_KT = (
    Path(__file__).resolve().parents[2]
    / "car"
    / "app"
    / "src"
    / "main"
    / "java"
    / "com"
    / "bradallan"
    / "garagedoor"
    / "net"
    / "BridgeRoutes.kt"
)

# `const val DEVICES = "/api/devices"`, and nothing else in the file.
DECLARATION = re.compile(r'const\s+val\s+(\w+)\s*=\s*"(/api/[^"]*)"')

# A path parameter, whatever either side happens to call it. The client
# writes {id}, FastAPI writes {identifier}; they are the same shape and
# the names are nobody's business but their own.
PARAMETER = re.compile(r"\{[^}]*\}")


def shape(path: str) -> str:
    return PARAMETER.sub("{}", path)


def client_routes() -> dict[str, str]:
    if not ROUTES_KT.exists():
        # A bridge-only checkout is a legitimate thing to have. Skipping
        # is honest; passing silently would not be.
        pytest.skip(f"no car sources at {ROUTES_KT}")
    declared = dict(DECLARATION.findall(ROUTES_KT.read_text(encoding="utf-8")))
    assert declared, f"{ROUTES_KT} declares no /api routes - has it moved?"
    return declared


def bridge_routes(app) -> set[str]:
    return {shape(route.path) for route in app.routes if hasattr(route, "path")}


def a_bridge(tmp_path):
    """A bridge with nothing in it. Routes are declared, not configured,
    so an empty catalogue declares every path a full one would."""
    store = TokenStore(tmp_path / "devices.json")
    phrase = EnrolmentPhrase(tmp_path / "phrase.json")
    clock = FakeClock()
    return create_app(
        Catalogue([]),
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(phrase=phrase),
        phrase,
        ActivityLog(tmp_path / "activity.json"),
        ExternalAddress(tmp_path / "external_address.json"),
        DeviceTypes([MerossDoorDriver(clock), SimulatedDoorDriver(clock)]),
        DeclaredDevices(tmp_path / "catalogue.json"),
    )


def test_every_path_the_client_asks_for_is_one_this_bridge_declares(tmp_path):
    """The whole test. Everything else here is diagnosis."""
    offered = bridge_routes(a_bridge(tmp_path))

    missing = {
        name: path
        for name, path in client_routes().items()
        if shape(path) not in offered
    }
    assert not missing, (
        "the car app asks for paths this bridge does not serve: "
        f"{missing}. Either the route was renamed here and BridgeRoutes.kt "
        "was not, or the other way round."
    )


def test_the_client_knows_enrolment_is_a_client_and_not_a_device():
    """The exact confusion that cost a day, pinned by name.

    Both paths exist and both answer, which is why nothing looked
    broken: posting to the devices path reached the admin route for
    ADDING A GARAGE DOOR and was refused for want of the phrase.
    """
    routes = client_routes()
    assert routes["CLIENTS"] == "/api/clients"
    assert routes["DEVICES"] == "/api/devices"
    assert routes["CLIENTS"] != routes["DEVICES"]
