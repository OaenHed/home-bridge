"""One Meross module, as config.toml describes it.

Its family, and why it is shaped this way, is in garagebridge.config.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MerossConfig:
    host: str
    device_key: str
    device_uuid: str
    # ZERO, not one. Verified against a real msg100 (firmware 7.1.1) on
    # 2026-11-21: it reports garageDoor as [{"channel":0,"open":1}]. The
    # old default of 1 made every read raise MerossProtocolError saying the
    # channel was not present - which reads like a protocol fault rather
    # than an off-by-one, and cost real time.
    channel: int = 0
    # Optional. With it, the bridge follows the device when DHCP moves it,
    # which is more robust than pinning the address in the router.
    device_mac: str = ""
