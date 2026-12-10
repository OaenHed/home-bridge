"""Asking a device whether its hardware is actually there.

A different question from `report`, and the distinction is the point: a
door that cannot be reached still reports, saying so. This asks whether
there is anything on the other end at all - the question somebody has
while typing an address into a form, and the one a failed press hangs on.

Every device answers it, including the ones with nothing to find.
"""

from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock

from garagebridge.device import DeviceUnreachable, DoorDevice, SensorReading
from garagebridge.door_controller import DoorController
from garagebridge.doorstate import DoorPosition
from garagebridge.iot import ProbeResult
from garagebridge.meross.discovery import FixedHost
from garagebridge.meross.meross_lan_door_device import SAME_NETWORK, MerossLanDoorDevice
from garagebridge.meross.protocol import MerossEnvelope
from garagebridge.simulated import SimulatedDoor, SimulatedDoorDevice

KEY = "not-a-real-key"
UUID = "0123456789abcdef0123aabbccddeeff"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


# -- the simulator -------------------------------------------------------


async def test_a_simulated_door_is_reachable_and_says_what_it_is(clock):
    """"Reachable" on its own would read as hardware having been found.

    Somebody looking at a device that will not move needs telling there
    is nothing on the network to go and look for.
    """
    found = await SimulatedDoor(clock=clock).probe()
    assert found.reachable is True
    assert "simulated" in found.detail
    assert "no hardware" in found.detail


# -- the inherited answer, for any door hardware -------------------------


class Absent(DoorDevice):
    """Hardware that is not there."""

    async def read(self) -> SensorReading:
        raise DeviceUnreachable("no answer from 192.0.2.9")

    async def request(self, target: DoorPosition) -> None:
        raise DeviceUnreachable("no answer from 192.0.2.9")


class Present(DoorDevice):
    async def read(self) -> SensorReading:
        return SensorReading(fully_closed=True)

    async def request(self, target: DoorPosition) -> None:
        pass


async def test_any_door_device_can_answer_without_writing_a_probe():
    """The default is written in terms of read(), which every one has."""
    assert (await Present().probe()).reachable is True
    assert (await Absent().probe()).reachable is False


async def test_an_unreachable_device_is_an_answer_not_an_exception():
    """It may be asked of a device configured moments ago that has never
    worked. Raising would make the caller handle the ordinary case."""
    found = await Absent().probe()
    assert found.reachable is False
    assert "192.0.2.9" in found.detail


async def test_a_door_asks_its_hardware_rather_than_its_own_memory(clock):
    """`online` is an accumulation - false after several failures, and
    stays false until something succeeds. A probe is a fresh question."""
    door = DoorController(device=Absent(), clock=clock)
    # Nothing has been read yet, so the controller believes nothing.
    assert door.status.online is False
    assert (await DoorController(device=Present(), clock=clock).probe()).reachable


# -- the Meross device, which has a better question to ask ---------------


def answering(payload: dict, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def refusing():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host", request=request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def a_meross(client, channel: int = 0) -> MerossLanDoorDevice:
    return MerossLanDoorDevice(
        address=FixedHost("192.0.2.9"),
        device_key=KEY,
        device_uuid=UUID,
        channel=channel,
        client=client,
    )


def system_all(channel: int = 0, firmware: str = "7.1.1") -> dict:
    """The shape a real MSG100 answers Appliance.System.All with."""
    return {
        "header": {"namespace": "Appliance.System.All", "method": "GETACK"},
        "payload": {
            "all": {
                "system": {"firmware": {"version": firmware}},
                "digest": {"garageDoor": [{"channel": channel, "open": 1}]},
            }
        },
    }


async def test_an_answering_device_reports_where_and_what(clock):
    device = a_meross(answering(system_all()))
    found = await device.probe()
    assert found.reachable is True
    assert "192.0.2.9" in found.detail
    assert "7.1.1" in found.detail


async def test_a_device_that_says_nothing_about_itself_is_still_reachable():
    """The firmware is a nicety. Its absence is not a fault."""
    device = a_meross(answering({"header": {}, "payload": {"all": {
        "digest": {"garageDoor": [{"channel": 0, "open": 0}]}}}}))
    assert (await device.probe()).reachable is True


async def test_nothing_answering_says_to_check_the_network():
    """The commonest cause, and the last thing anybody thinks of: this
    protocol is LAN-only, so the two have to be on the same network."""
    found = await a_meross(refusing()).probe()
    assert found.reachable is False
    assert "same network" in found.detail
    assert SAME_NETWORK in found.detail


async def test_a_wrong_channel_is_not_reported_as_unreachable():
    """It answered and it signed our request, so the address and the key
    are both right. Calling that "unreachable" would send somebody to
    check a network that is working."""
    device = a_meross(answering(system_all(channel=0)), channel=3)
    found = await device.probe()
    assert found.reachable is False
    assert "answered at 192.0.2.9" in found.detail
    assert "same network" not in found.detail


async def test_a_probe_ignores_the_backoff_it_is_asked_during():
    """Backoff stops a service hammering a device that cannot answer.
    Somebody pressing a button to ask is not that - and refusing to look
    because of what happened a minute ago is the opposite of the request.
    """
    device = a_meross(refusing())
    # Fail once, which arms the cool-off.
    assert (await device.probe()).reachable is False
    # A read now is refused without touching the network...
    with pytest.raises(DeviceUnreachable) as resting:
        await device.read()
    assert "waiting" in str(resting.value)

    # ...but a probe tries anyway, and finds the device back.
    device._client = answering(system_all())
    assert (await device.probe()).reachable is True


async def test_a_failed_probe_re_arms_the_cool_off():
    """Otherwise a button could be held down to do exactly what the
    backoff exists to prevent."""
    device = a_meross(refusing())
    await device.probe()
    assert device._resting() > 0


async def test_the_probe_is_signed_like_any_other_request():
    """A device answering an unsigned request would prove nothing about
    the key, which is one of the things this is checking."""
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen.append(json.loads(request.content))
        return httpx.Response(200, json=system_all())

    await a_meross(httpx.AsyncClient(transport=httpx.MockTransport(handler))).probe()

    header = seen[0]["header"]
    assert header["namespace"] == "Appliance.System.All"
    # The same envelope every other message uses - signature included.
    expected = MerossEnvelope(key=KEY).build("Appliance.System.All", "GET", {})
    assert set(header) == set(expected["header"])
    assert header["sign"]
