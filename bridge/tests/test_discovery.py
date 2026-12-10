from __future__ import annotations

import httpx
import pytest
from conftest import FakeClock  # noqa: F401  (keeps sys.path setup in one place)

from garagebridge.device import DeviceUnreachable
from garagebridge.doorstate import DoorPosition
from garagebridge.meross.discovery import FixedHost, HostAddress, MacTrackedHost, NeighbourTable
from garagebridge.meross.meross_lan_door_device import MerossLanDoorDevice

ARP_SAMPLE = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1     0x1         0x2         c0:c9:e3:fd:99:30     *        wlan0
192.168.1.128   0x1         0x2         c4:e7:ae:2b:f1:49     *        wlan0
192.168.1.200   0x1         0x0         00:00:00:00:00:00     *        wlan0
"""


@pytest.fixture
def arp_file(tmp_path):
    path = tmp_path / "arp"
    path.write_text(ARP_SAMPLE)
    return path


# -- reading the kernel's neighbour table ---------------------------------


def test_neighbour_table_finds_a_mac(arp_file):
    table = NeighbourTable(source=arp_file)
    assert table.lookup("c4:e7:ae:2b:f1:49") == "192.168.1.128"


def test_neighbour_table_is_case_and_separator_insensitive(arp_file):
    table = NeighbourTable(source=arp_file)
    assert table.lookup("C4-E7-AE-2B-F1-49") == "192.168.1.128"


def test_neighbour_table_ignores_unresolved_entries(arp_file):
    """A row of zeroes means the kernel asked and got no answer."""
    table = NeighbourTable(source=arp_file)
    assert table.lookup("00:00:00:00:00:00") is None


def test_a_missing_arp_file_is_not_fatal(tmp_path):
    # Windows has no /proc. Reading it must degrade, not explode.
    table = NeighbourTable(source=tmp_path / "nope")
    assert table.lookup("c4:e7:ae:2b:f1:49") is None


# -- following the device around ------------------------------------------


async def test_a_fixed_host_never_moves():
    host = FixedHost("192.168.1.128")
    assert host.current() == "192.168.1.128"
    assert await host.rediscover() is None


async def test_rediscovery_reports_nothing_when_the_address_is_unchanged(arp_file):
    host = MacTrackedHost(
        host="192.168.1.128",
        mac="c4:e7:ae:2b:f1:49",
        neighbours=NeighbourTable(source=arp_file),
    )
    assert await host.rediscover() is None
    assert host.current() == "192.168.1.128"


async def test_rediscovery_follows_the_mac_to_a_new_address(arp_file):
    # The device was at .99; DHCP has since moved it to .128.
    host = MacTrackedHost(
        host="192.168.1.99",
        mac="c4:e7:ae:2b:f1:49",
        neighbours=NeighbourTable(source=arp_file),
    )

    moved = await host.rediscover()

    assert moved == "192.168.1.128"
    assert host.current() == "192.168.1.128", "the new address must stick"


# -- the device retrying after it moves -----------------------------------


class ScriptedHost(HostAddress):
    """A host that moves once, on demand, without touching the network."""

    def __init__(self, first: str, second: str | None) -> None:
        self._host = first
        self._second = second
        self.rediscoveries = 0

    def current(self) -> str:
        return self._host

    async def rediscover(self) -> str | None:
        self.rediscoveries += 1
        if self._second is None or self._second == self._host:
            return None
        self._host = self._second
        return self._second


def _client_that_only_answers(good_host: str) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        if good_host not in str(request.url):
            raise httpx.ConnectTimeout("")
        return httpx.Response(
            200, json={"payload": {"state": [{"channel": 1, "open": 0}]}}
        )

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_a_moved_device_is_found_and_the_request_retried():
    address = ScriptedHost("192.168.1.99", "192.168.1.128")
    device = MerossLanDoorDevice(
        address=address,
        device_key="k",
        device_uuid="u",
        client=_client_that_only_answers("192.168.1.128"),
    )

    reading = await device.read()

    assert reading.fully_closed is True
    assert address.rediscoveries == 1


async def test_the_original_error_surfaces_when_the_device_is_really_gone():
    address = ScriptedHost("192.168.1.99", None)
    device = MerossLanDoorDevice(
        address=address,
        device_key="k",
        device_uuid="u",
        client=_client_that_only_answers("192.168.1.128"),
    )

    with pytest.raises(DeviceUnreachable) as failure:
        await device.read()

    # The empty-message problem: the type name must still make it out.
    assert "ConnectTimeout" in str(failure.value)
    assert address.rediscoveries == 1


async def test_a_command_also_retries_after_a_move():
    address = ScriptedHost("192.168.1.99", "192.168.1.128")
    device = MerossLanDoorDevice(
        address=address,
        device_key="k",
        device_uuid="u",
        client=_client_that_only_answers("192.168.1.128"),
    )

    await device.request(DoorPosition.OPEN)

    assert address.rediscoveries == 1
