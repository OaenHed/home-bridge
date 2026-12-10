"""The whole config file, read and checked.

Its family, and why it is shaped this way, is in garagebridge.config.
"""

from __future__ import annotations

from dataclasses import dataclass
from .config_error import ConfigError
from .door_config import DoorConfig


MINIMUM_TOKEN_LENGTH = 24


@dataclass(frozen=True)
class BridgeConfig:
    api_token: str
    bind_host: str = "127.0.0.1"
    bind_port: int = 8420
    poll_seconds: float = 0.0
    # Every door this bridge answers for, in the order configured. The
    # order is the only thing the bridge decides about them; everything
    # else each door decides for itself.
    doors: tuple[DoorConfig, ...] = ()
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

    # Everything worth saying out loud about the file that was read - a
    # setting that is no longer looked at, say. The service logs these on
    # startup and check-config prints them; neither invents any.
    #
    # A field rather than something derived from the doors, because a
    # retired BRIDGE setting has to be reported by a file that declares
    # no doors at all - which is the ordinary state after an import.
    notices: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if len(self.api_token) < MINIMUM_TOKEN_LENGTH:
            raise ConfigError(
                f"api_token must be at least {MINIMUM_TOKEN_LENGTH} characters - "
                "this token is the only thing standing between the internet and "
                "your garage"
            )
        # No check that there are any doors. A config describing none is
        # the NORMAL state once the devices have been imported - the
        # whole point of deleting those sections is that they stop
        # mattering - and refusing it would make the last step of the
        # migration break the bridge.
        seen: set[str] = set()
        for door in self.doors:
            if door.identifier in seen:
                # Two doors answering to one id would make every route
                # and every log line ambiguous, and the second would
                # silently shadow the first.
                raise ConfigError(f"two doors share the id {door.identifier!r}")
            seen.add(door.identifier)
