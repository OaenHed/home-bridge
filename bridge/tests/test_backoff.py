"""Not making an unresponsive device worse.

Written after an incident. The MSG100 had been up for three hours; within
minutes of the bridge beginning to poll it, it went offline entirely - LED
red, gone from the Meross app. Stopping the bridge brought it back with no
power cycle, which is what identified the cause.

Every attempt was opening a socket on an ESP-class chip and holding it
until a ten second timeout expired. Those sockets number in the handful.
Once they were gone the device could not hold its own cloud connection
either.

So: a failure must cost a pause, and the pause must grow. Retrying an
unresponsive device immediately does not reach it sooner - it keeps it
down.
"""

from __future__ import annotations

import httpx
import pytest

from garagebridge.device import DeviceUnreachable
from garagebridge.meross.discovery import FixedHost
from garagebridge.meross.meross_lan_door_device import (
    BACKOFF_BASE,
    BACKOFF_CEILING,
    MerossLanDoorDevice,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class CountingClient:
    """Stands in for httpx. Counts how often the network was touched."""

    def __init__(self, fail: bool = True) -> None:
        self.attempts = 0
        self.fail = fail

    async def post(self, url, json=None):
        self.attempts += 1
        if self.fail:
            raise httpx.ConnectTimeout("no answer")
        return httpx.Response(
            200,
            json={"payload": {"state": [{"channel": 1, "open": 0}]}},
            request=httpx.Request("POST", url),
        )


def build(client, clock) -> MerossLanDoorDevice:
    return MerossLanDoorDevice(
        address=FixedHost("192.168.1.116"),
        device_key="k",
        device_uuid="u",
        client=client,
        monotonic=clock,
    )


async def test_a_failure_stops_us_trying_again_immediately():
    clock = FakeClock()
    client = CountingClient()
    device = build(client, clock)

    with pytest.raises(DeviceUnreachable):
        await device.read()
    first = client.attempts

    with pytest.raises(DeviceUnreachable):
        await device.read()

    assert client.attempts == first, "second call must not touch the network"


async def test_the_pause_expires():
    clock = FakeClock()
    client = CountingClient()
    device = build(client, clock)

    with pytest.raises(DeviceUnreachable):
        await device.read()
    before = client.attempts

    clock.advance(BACKOFF_BASE + 1)
    with pytest.raises(DeviceUnreachable):
        await device.read()

    assert client.attempts > before


async def test_the_pause_grows():
    clock = FakeClock()
    client = CountingClient()
    device = build(client, clock)

    # Three real failures, each separated by enough time to be allowed
    # another go. No advance after the last one - that is the point.
    for index in range(3):
        with pytest.raises(DeviceUnreachable):
            await device.read()
        if index < 2:
            clock.advance(BACKOFF_CEILING + 1)

    attempts = client.attempts
    # After three failures the wait is 4x the base, so a base-length pause
    # is no longer enough to earn another attempt.
    clock.advance(BACKOFF_BASE)
    with pytest.raises(DeviceUnreachable):
        await device.read()

    assert client.attempts == attempts


async def test_the_pause_is_capped():
    clock = FakeClock()
    client = CountingClient()
    device = build(client, clock)

    for _ in range(20):
        with pytest.raises(DeviceUnreachable):
            await device.read()
        clock.advance(BACKOFF_CEILING + 1)

    attempts = client.attempts
    clock.advance(BACKOFF_CEILING + 1)
    with pytest.raises(DeviceUnreachable):
        await device.read()

    assert client.attempts > attempts, "backoff must not grow without limit"


async def test_success_clears_the_pause():
    clock = FakeClock()
    client = CountingClient()
    device = build(client, clock)

    with pytest.raises(DeviceUnreachable):
        await device.read()

    client.fail = False
    clock.advance(BACKOFF_BASE + 1)
    await device.read()

    # Back to normal: the very next call goes straight out.
    attempts = client.attempts
    await device.read()
    assert client.attempts == attempts + 1
