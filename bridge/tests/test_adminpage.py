"""The one address this bridge guesses, and the cases where it won't.

A line in a log that sends somebody to a dead URL wastes more time than no
line at all, so each of the three answers is pinned here: the URL, the
reason there is no URL, and the port alone when the host cannot tell what
it is called on the LAN.
"""

from __future__ import annotations

import ipaddress

from garagebridge.admin_page import AdminPage, detect_lan_address


def never_detects() -> None:
    """A host with no route out - a Pi whose network is not up yet."""
    return None


def detects(address: str):
    def found() -> str:
        return address

    return found


def test_a_wildcard_bind_is_reported_as_the_detected_address():
    """0.0.0.0 is not something anybody can type, which is the whole
    reason this class exists."""
    page = AdminPage("0.0.0.0", 8420, "/admin", detect=detects("192.168.1.126"))
    assert page.describe() == "http://192.168.1.126:8420/admin"


def test_a_named_bind_address_is_used_as_given():
    """It is what somebody asked us to listen on, so it is what they
    should type. Nothing is detected in this case."""
    page = AdminPage("192.168.1.126", 8420, "/admin", detect=never_detects)
    assert page.describe() == "http://192.168.1.126:8420/admin"


def test_a_loopback_bind_says_it_is_unreachable_rather_than_offering_a_url():
    """/admin refuses loopback by construction - EnrolmentPolicy treats it
    as a tunnel - so a URL here would be dead on arrival twice over."""
    described = AdminPage("127.0.0.1", 8420, "/admin").describe()
    assert "unreachable" in described
    assert "http://127.0.0.1" not in described
    # And it says what to change, because that is the only useful part.
    assert "bind_host" in described


def test_localhost_is_recognised_as_loopback():
    """The spelling everybody actually writes."""
    assert "unreachable" in AdminPage("localhost", 8420, "/admin").describe()


def test_an_undetectable_host_offers_the_port_rather_than_a_guess():
    page = AdminPage("0.0.0.0", 8420, "/admin", detect=never_detects)
    described = page.describe()
    assert "port 8420" in described
    assert "http://" not in described


def test_the_port_and_path_come_from_the_caller():
    """So the path a person is told to open is the one api.py serves -
    see ADMIN_PATH, which both of them read."""
    page = AdminPage("0.0.0.0", 9000, "/admin", detect=detects("10.0.0.5"))
    assert page.describe() == "http://10.0.0.5:9000/admin"


def test_the_route_and_the_advertised_path_are_the_same_string():
    """api.py declares its route with ADMIN_PATH and this module owns it.

    It lives in adminpage.py rather than api.py so that check-config can
    print it without importing fastapi - the deploy asks check-config
    before restarting, on a machine where the venv may be half-built.
    """
    from garagebridge import api
    from garagebridge.admin_page import ADMIN_PATH

    assert api.ADMIN_PATH is ADMIN_PATH
    assert ADMIN_PATH == "/admin"


def test_detection_returns_a_private_address_or_nothing():
    """Run against this machine's real network, so it pins the contract
    rather than a mock: whatever comes back is usable, or it is None.

    Never a public address - that would put the house's external address
    in the journal, for a page refused from outside anyway.
    """
    found = detect_lan_address()
    if found is None:
        return
    address = ipaddress.ip_address(found)
    assert address.is_private
    assert not address.is_loopback
