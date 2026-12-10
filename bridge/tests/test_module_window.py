"""The module's door timer, asked of the module.

It was a field on the Add-a-door form for a day. The owner read the
"door open/close duration" slider in the Meross app and typed the number
in, which is one fact in two places with nothing obliging them to agree -
and when nobody typed anything, the factory figure stood in for it and
greyed a working button for fifteen seconds after every stop.

The slider is the fact. These pin that the device asks it, that an
unhelpful answer is an ordinary answer, and that not knowing withholds
nothing rather than guessing.
"""

from __future__ import annotations

import httpx
import pytest

from garagebridge.meross.meross_lan_door_device import MerossLanDoorDevice
from garagebridge.meross.protocol import (
    NAMESPACE_GARAGE_CONFIG,
    NAMESPACE_SYSTEM_ALL,
    read_repeat_window,
)

pytestmark = pytest.mark.anyio


SHUT = {"payload": {"all": {"digest": {"garageDoor": [{"channel": 0, "open": 0}]}}}}


class FakeHost:
    def __init__(self, host: str = "10.0.0.5") -> None:
        self._host = host

    def current(self) -> str:
        return self._host

    async def rediscover(self):
        return None


def a_device(handler) -> MerossLanDoorDevice:
    """A real MerossLanDoorDevice talking to a transport we control."""
    return MerossLanDoorDevice(
        address=FakeHost(),
        device_key="k",
        device_uuid="u",
        channel=0,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def answering(config: dict | None, seen: list[str]) -> object:
    def handler(request: httpx.Request) -> httpx.Response:
        namespace = request.read().decode()
        if NAMESPACE_GARAGE_CONFIG in namespace:
            seen.append(NAMESPACE_GARAGE_CONFIG)
            if config is None:
                raise httpx.ReadTimeout("accepted and never answered")
            return httpx.Response(200, json={"payload": config})
        seen.append(NAMESPACE_SYSTEM_ALL)
        return httpx.Response(200, json=SHUT)

    return handler


# ----------------------------------------------------- reading the answer


def test_a_duration_in_millis_is_read_as_seconds():
    answer = {"payload": {"config": {
        "channel": 0, "doorOpenDuration": 5000, "doorCloseDuration": 5000}}}

    assert read_repeat_window(answer, 0) == pytest.approx(5.0)


def test_the_longer_of_the_two_wins():
    """One slider sets both, so they agree in practice. Where they do
    not, under-stating the window sends a press that is dropped."""
    answer = {"payload": {"config": {
        "doorOpenDuration": 5000, "doorCloseDuration": 15000}}}

    assert read_repeat_window(answer, 0) == pytest.approx(15.0)


def test_a_payload_naming_no_duration_is_not_an_error():
    """Nothing has ever seen this firmware's reply. A parser that raised
    would turn the evidence into an error message."""
    assert read_repeat_window({"payload": {"config": {"doorEnable": 1}}}, 0) is None
    assert read_repeat_window({"payload": {}}, 0) is None
    assert read_repeat_window({}, 0) is None


# ------------------------------------------------------- asking for it


async def test_the_device_asks_the_module_and_answers_for_itself():
    seen: list[str] = []
    device = a_device(answering(
        {"config": {"channel": 0, "doorOpenDuration": 5000}}, seen))

    assert device.repeat_window_seconds == 0.0, "nothing asked, nothing known"
    await device.read()

    assert NAMESPACE_GARAGE_CONFIG in seen
    assert device.repeat_window_seconds == pytest.approx(5.0)


async def test_it_is_asked_once_and_not_on_every_poll():
    """A second HTTP round trip per read, against a chip with a handful
    of sockets, is how this device was knocked off the air once."""
    seen: list[str] = []
    device = a_device(answering({"config": {"doorOpenDuration": 5000}}, seen))

    for _ in range(4):
        await device.read()

    assert seen.count(NAMESPACE_GARAGE_CONFIG) == 1
    assert seen.count(NAMESPACE_SYSTEM_ALL) == 4


async def test_a_firmware_that_never_answers_costs_one_read_and_nothing_else():
    """The sibling State namespace accepts a GET on this firmware and
    then never replies. If Config does the same it must not take the
    sensor down with it: the optional read is outside the backoff."""
    seen: list[str] = []
    device = a_device(answering(None, seen))

    reading = await device.read()
    assert reading.fully_closed, "the read that matters still worked"
    assert device.repeat_window_seconds == 0.0, "unknown withholds nothing"

    # And the door is still readable - no cool-off was armed by it.
    assert (await device.read()).fully_closed
    assert seen.count(NAMESPACE_GARAGE_CONFIG) == 1, "asked once, then left alone"


async def test_a_probe_asks_again():
    """The slider moves in the Meross app and nothing tells us. A probe
    is the one place somebody has said "go and look now"."""
    seen: list[str] = []
    device = a_device(answering({"config": {"doorOpenDuration": 5000}}, seen))
    await device.read()

    await device.probe()

    assert seen.count(NAMESPACE_GARAGE_CONFIG) == 2
