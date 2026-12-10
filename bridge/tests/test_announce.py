"""What the bridge offers to tell the LAN about itself, and what it won't.

The address in a record is the address somebody's car will dial, and an
mDNS record is cached by anything on the segment that feels like it - so
a wrong one is worse than none at all. These pin the three answers and
the rule that an advert never costs the bridge its service.
"""

from __future__ import annotations

import pytest

from garagebridge.bridge_announcement import SERVICE_TYPE, BridgeAnnouncement


def never_detects() -> None:
    """A Pi whose network is not up yet."""
    return None


def detects(address: str):
    def found() -> str:
        return address

    return found


def test_a_wildcard_bind_publishes_the_detected_address():
    """0.0.0.0 is not an address anything can connect to, which is the
    whole reason the detection exists."""
    announcement = BridgeAnnouncement(
        "0.0.0.0", 8420, detect=detects("192.168.1.126")
    )
    assert announcement.address == "192.168.1.126"


def test_a_named_bind_is_published_as_given():
    """It is what the socket is listening on, so it is what a client
    should dial. Nothing is detected in this case."""
    announcement = BridgeAnnouncement(
        "192.168.1.126", 8420, detect=never_detects
    )
    assert announcement.address == "192.168.1.126"


def test_loopback_publishes_nothing():
    """Nothing that could hear the advert could use it. A record here
    would put an entry in somebody's list that fails when picked - see
    AdminPage, which refuses to print a URL for the same reason."""
    assert BridgeAnnouncement("127.0.0.1", 8420).address is None


def test_localhost_is_recognised_as_loopback():
    """The spelling everybody actually writes."""
    assert BridgeAnnouncement("localhost", 8420).address is None


def test_an_undetectable_host_publishes_nothing():
    announcement = BridgeAnnouncement("0.0.0.0", 8420, detect=never_detects)
    assert announcement.address is None


def test_the_advertised_name_is_the_host_s_own():
    """A list of bridges reading "homecontrol" beats one reading
    192.168.1.126, which is the thing this exists to stop people
    reading."""
    announcement = BridgeAnnouncement("0.0.0.0", 8420, name="homecontrol")
    assert announcement.service_name == f"homecontrol.{SERVICE_TYPE}"


@pytest.mark.asyncio
async def test_a_bridge_that_cannot_announce_still_runs():
    """The ordering that matters: an advert is a convenience and the
    bridge is not. Loopback is the case that needs no network at all to
    exercise - nothing is registered, nothing raises, and start() says
    so rather than throwing."""
    announcement = BridgeAnnouncement("127.0.0.1", 8420)

    assert await announcement.start() is False
    # And closing something that never opened is not an error either,
    # because the service's finally block does not know which happened.
    await announcement.aclose()


@pytest.mark.asyncio
async def test_closing_twice_is_harmless():
    announcement = BridgeAnnouncement("127.0.0.1", 8420)
    await announcement.aclose()
    await announcement.aclose()
