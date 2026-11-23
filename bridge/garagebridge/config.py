"""Configuration, loaded once and handed round as a value."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

TOKEN_ENV_VAR = "GARAGEBRIDGE_TOKEN"
MINIMUM_TOKEN_LENGTH = 24


class ConfigError(Exception):
    pass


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


@dataclass(frozen=True)
class BridgeConfig:
    api_token: str
    bind_host: str = "127.0.0.1"
    bind_port: int = 8420
    # Measured with a stopwatch on the real door, average of three:
    # 12.5s to open, 11.0s to close. Deliberately NOT taken from the
    # Meross app, whose dropdown only offers multiples of five and so
    # cannot express either number.
    #
    # open_seconds is the one that matters. Nothing corrects it - there is
    # no sensor at the top - and it decides when `opening` becomes `open`,
    # and therefore whether the next press stops the door or closes it.
    # It leans LOW on purpose: guessing short means a press stops a door
    # that is still moving (harmless), guessing long means a press meant
    # to stop it closes it instead (not harmless).
    open_seconds: float = 12.0
    # Only ever used to decide a close is overdue. The reed switch reports
    # the actual arrival, so this does not need to be precise.
    close_seconds: float = 11.0
    close_grace_seconds: float = 5.0
    poll_seconds: float = 0.0
    simulate: bool = False
    meross: MerossConfig | None = None
    # Where the enrolled devices live. Empty means "devices.json beside the
    # config file", which is what you want unless you are testing.
    token_store: str = ""
    # Which addresses may enrol. Empty means any private address except
    # loopback - see EnrolmentPolicy for why loopback is always refused.
    enrol_networks: tuple[str, ...] = ()
    # A shared phrase a device must also present to enrol. Empty means the
    # network check alone decides - fine where only your own devices have
    # ever been on the main SSID, weak where the wifi password gets shared.
    enrol_challenge: str = ""
    # Where this config was read from, so paths relative to it resolve.
    source_path: str = ""

    def __post_init__(self) -> None:
        if len(self.api_token) < MINIMUM_TOKEN_LENGTH:
            raise ConfigError(
                f"api_token must be at least {MINIMUM_TOKEN_LENGTH} characters - "
                "this token is the only thing standing between the internet and "
                "your garage"
            )
        if not self.simulate and self.meross is None:
            raise ConfigError("set simulate = true, or provide a [meross] section")


def load_config(path: Path) -> BridgeConfig:
    if not path.is_file():
        raise ConfigError(f"no config file at {path}")

    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    bridge = raw.get("bridge", {})
    meross_section = raw.get("meross")

    meross = None
    if meross_section is not None:
        missing = [
            field
            for field in ("host", "device_key", "device_uuid")
            if not meross_section.get(field)
        ]
        if missing:
            raise ConfigError(f"[meross] is missing: {', '.join(missing)}")
        meross = MerossConfig(
            host=meross_section["host"],
            device_key=meross_section["device_key"],
            device_uuid=meross_section["device_uuid"],
            channel=int(meross_section.get("channel", 0)),
            device_mac=str(meross_section.get("device_mac", "")).strip(),
        )

    token = os.environ.get(TOKEN_ENV_VAR) or bridge.get("api_token", "")

    return BridgeConfig(
        api_token=token,
        bind_host=bridge.get("bind_host", "127.0.0.1"),
        bind_port=int(bridge.get("bind_port", 8420)),
        # travel_seconds is the old single value; honour it for both if a
        # config predates the split.
        open_seconds=float(
            bridge.get("open_seconds", bridge.get("travel_seconds", 12.0))
        ),
        close_seconds=float(
            bridge.get("close_seconds", bridge.get("travel_seconds", 11.0))
        ),
        close_grace_seconds=float(bridge.get("close_grace_seconds", 5.0)),
        poll_seconds=float(bridge.get("poll_seconds", 0.0)),
        simulate=bool(bridge.get("simulate", False)),
        meross=meross,
        token_store=str(bridge.get("token_store", "")).strip(),
        enrol_networks=tuple(bridge.get("enrol_networks", []) or ()),
        enrol_challenge=str(bridge.get("enrol_challenge", "")).strip(),
        source_path=str(path),
    )
