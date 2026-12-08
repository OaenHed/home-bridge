"""The relay fires on a CHANGE, so we never send the same thing twice.

WHAT HAPPENED. A door was opened, stopped six seconds later, and asked
to close five seconds after that. The stop and the close are the same
command as far as this API goes - both are "put the door closed" - so
the identical payload went out twice and the second did nothing at all.
The door stood still. The same command twenty-eight seconds later
worked.

The owner's words, which turned out to be the whole diagnosis: *the
garage door did not move when I sent it a command to move*. The bridge
had recorded a successful press, because sending a state and having a
relay fire are not the same event and nothing here could tell them
apart.

WHY THE VALUE DOES NOT MEAN ANYTHING. There is no "press the button" on
an MSG100. There is only "put the door in this state", and the contact
closes when that changes what the module is acting on. Which way the
door then travels is the opener's decision, from a single button, as it
has always been. So sending "open" to close a door is not a lie - it is
the only sentence this device understands that means "click".
"""

from __future__ import annotations

import httpx
import pytest

from garagebridge.doorstate import DoorPosition
from garagebridge.meross.discovery import FixedHost
from garagebridge.meross.lan_device import MerossLanDoorDevice

pytestmark = pytest.mark.anyio


class FakeClock:
    """Callable, because that is what the device takes - the same shape
    test_backoff uses, and for the same reason: no test ever sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Recorder:
    """Answers every SET, and remembers what it was asked for."""

    def __init__(self) -> None:
        self.sent: list[int] = []

    async def post(self, url, json=None):
        state = json["payload"].get("state")
        if state is not None:
            self.sent.append(state["open"])
        return httpx.Response(
            200,
            json={"payload": {"state": [{"channel": 0, "open": 0}]}},
            request=httpx.Request("POST", url),
        )


def a_device(client, clock, transit=20.0) -> MerossLanDoorDevice:
    return MerossLanDoorDevice(
        address=FixedHost("192.168.1.116"),
        device_key="k",
        device_uuid="u",
        channel=0,
        client=client,
        monotonic=clock,
        transit_seconds=transit,
    )


async def test_the_second_identical_command_goes_out_inverted():
    """The exact sequence that left a door standing still."""
    clock = FakeClock()
    client = Recorder()
    device = a_device(client, clock)

    await device.request(DoorPosition.OPEN)        # off the floor
    clock.advance(6.0)
    await device.request(DoorPosition.CLOSED)      # stop
    clock.advance(5.0)
    await device.request(DoorPosition.CLOSED)      # close - did nothing

    assert client.sent == [1, 0, 1], (
        "the third command must differ from the second, or the relay "
        "never closes and the door does not move"
    )


async def test_a_repeat_after_the_window_is_sent_as_asked():
    """Once the module has settled back on the reed switch, the
    caller's rule is right again - and inverting then would send
    exactly what the module already believes, which fires nothing."""
    clock = FakeClock()
    client = Recorder()
    device = a_device(client, clock, transit=20.0)

    await device.request(DoorPosition.CLOSED)
    clock.advance(25.0)
    await device.request(DoorPosition.CLOSED)

    assert client.sent == [0, 0]


async def test_alternating_commands_are_left_alone():
    clock = FakeClock()
    client = Recorder()
    device = a_device(client, clock)

    await device.request(DoorPosition.OPEN)
    clock.advance(1.0)
    await device.request(DoorPosition.CLOSED)
    clock.advance(1.0)
    await device.request(DoorPosition.OPEN)

    assert client.sent == [1, 0, 1]


async def test_three_repeats_keep_alternating():
    # Each one has to differ from the one before it, not from the first.
    clock = FakeClock()
    client = Recorder()
    device = a_device(client, clock)

    for _ in range(4):
        await device.request(DoorPosition.CLOSED)
        clock.advance(2.0)

    assert client.sent == [0, 1, 0, 1]


async def test_a_command_that_never_arrived_is_not_remembered():
    """A send that failed cannot be what the module is acting on, and
    treating it as such would invert the next press for nothing."""

    class Refusing:
        def __init__(self) -> None:
            self.sent: list[int] = []

        async def post(self, url, json=None):
            raise httpx.ConnectTimeout("no answer")

    clock = FakeClock()
    device = a_device(Refusing(), clock)

    with pytest.raises(Exception):
        await device.request(DoorPosition.CLOSED)

    client = Recorder()
    device._client = client
    device._quiet_until = 0.0
    await device.request(DoorPosition.CLOSED)

    assert client.sent == [0], "nothing landed, so nothing to differ from"
