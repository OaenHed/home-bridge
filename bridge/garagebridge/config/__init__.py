"""Configuration, loaded once and handed round as a value."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path


from .bridge_config import BridgeConfig
from .config_error import ConfigError
from .door_config import DoorConfig
from .meross_config import MerossConfig
from .simulated_config import SimulatedConfig


__all__ = [
    "BridgeConfig",
    "ConfigError",
    "DoorConfig",
    "MerossConfig",
    "SimulatedConfig",
    "TOKEN_ENV_VAR",
    "RETIRED_SIMULATE",
    "state_file",
    "load_config",
]


TOKEN_ENV_VAR = "GARAGEBRIDGE_TOKEN"


RETIRED_SIMULATE = """`simulate` is no longer read.

A door with no hardware is a door of its own now, not a mode of the real
one - so there is nothing to set on the garage to make it pretend:

    [[door]]
    id = "test"
    name = "Test door"
    open_seconds = 12.0
    close_seconds = 11.0
    [door.simulated]

Delete the `simulate` line. A real door keeps its opener in a
[door.meross] section, and the two can sit side by side."""


def state_file(config: BridgeConfig, name: str = "devices.json") -> Path:
    """Where a piece of mutable state is kept, by name.

    Four files live there: the enrolled device tokens, the enrolment
    phrase, the activity log and the declared devices.

    Under systemd the install directory is read-only on purpose
    (ProtectSystem=strict), so state cannot live beside the config.
    systemd hands the service a writable directory of its own in
    $STATE_DIRECTORY - that is what StateDirectory= in the unit is for -
    and it survives redeploys, which an install directory does not.

    Outside systemd, beside the config file, which is what a developer
    running this by hand expects.

    It lives in config.py, with no import heavier than the standard
    library, so that a command run BY HAND can work out the same answer
    without needing fastapi installed. $STATE_DIRECTORY is set for the
    service and not for a root shell, though, which is why `import-doors`
    takes an explicit --store and prints what it used.
    """
    if config.token_store:
        return Path(config.token_store).with_name(name)

    state = os.environ.get("STATE_DIRECTORY", "").split(":")[0]
    if state:
        return Path(state) / name

    if config.source_path:
        return Path(config.source_path).resolve().parent / name
    return Path(name)


def load_config(path: Path) -> BridgeConfig:
    if not path.is_file():
        raise ConfigError(f"no config file at {path}")

    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    bridge = raw.get("bridge", {})
    token = os.environ.get(TOKEN_ENV_VAR) or bridge.get("api_token", "")

    # Checked whether or not this file describes any doors: `simulate`
    # was a [bridge] setting, so the one place it has to be caught is
    # here rather than inside a door that may not exist.
    notices = _simulate_notice(bridge, "[bridge]")
    doors = _doors(raw, bridge)
    for door in doors:
        notices += door.notices

    return BridgeConfig(
        api_token=token,
        bind_host=bridge.get("bind_host", "127.0.0.1"),
        bind_port=int(bridge.get("bind_port", 8420)),
        poll_seconds=float(bridge.get("poll_seconds", 0.0)),
        doors=doors,
        notices=notices,
        token_store=str(bridge.get("token_store", "")).strip(),
        enrol_networks=tuple(bridge.get("enrol_networks", []) or ()),
        enrol_challenge=str(bridge.get("enrol_challenge", "")).strip(),
        source_path=str(path),
    )


def _doors(raw: dict, bridge: dict) -> tuple[DoorConfig, ...]:
    """The doors this file DESCRIBES, which is not what the bridge runs.

    Read for one purpose only: `import-doors`, which turns them into
    declared devices once, by hand. The service builds its catalogue from
    the saved list and never from here.

    **Nothing is synthesised.** A file with no doors describes no doors,
    full stop. This used to invent one - identifier "garage", timings
    from [bridge], opener from a top-level [meross] - on the grounds
    that every config predating plural doors looked like that. It then
    did exactly what the rest of this design forbids: somebody deleted
    their door sections, as the import told them to, and the loader
    conjured a door called `garage` they had never declared and then
    refused to start because it had no opener.

    The old spelling is still READ when it is actually there, so an
    ancient config can be imported. It is no longer assumed.
    """
    declared = raw.get("door")
    if isinstance(declared, dict):
        # `[door.simulated]` with no `[[door]]` above it makes `door` a
        # table rather than a list. Caught here because enumerating it
        # would hand each KEY to the door reader and fail with an
        # AttributeError about strings, four frames down.
        raise ConfigError(
            "[door.simulated] or [door.meross] appears without a [[door]] "
            "above it - an opener belongs to a door, and a door header "
            "takes two brackets"
        )
    if declared:
        return tuple(_door(entry, index) for index, entry in enumerate(declared))
    if raw.get("meross") is not None:
        return (_legacy_door(raw, bridge),)
    return ()


def _simulate_notice(entry: dict, where: str) -> tuple[str, ...]:
    """What to do about a `simulate` line, which depends on what it says.

    `simulate = true` is REFUSED. It would leave somebody believing they
    were on a simulation while the relay was live, which is the one
    mistake this whole change exists to make impossible.

    `simulate = false` is accepted and complained about. It agrees with
    reality - the door is real, and now says so by having a real opener
    section - so refusing it would take a working garage off the air to
    correct a line that was already right. That matters because this is
    the line a live config is most likely to be carrying: the old
    template wrote `simulate`, and the deploy preserves whatever it
    finds. Refusing would turn one redeploy into two for no safety gain.

    But not SILENTLY accepted. An unread setting that looks like it is
    doing something is how `travel_seconds` sat in the fresh-install
    template doing nothing while a measured figure was ignored. So it
    comes back as a notice: logged on startup, printed by check-config,
    and visible until somebody deletes the line.
    """
    if "simulate" not in entry:
        return ()
    if entry["simulate"]:
        raise ConfigError(f"{where}: {RETIRED_SIMULATE}")
    return (
        f"{where}: `simulate = false` is no longer read and does nothing - "
        "delete the line. This door is real because it has an opener "
        "section, not because of that.",
    )


def _door(entry: dict, index: int) -> DoorConfig:
    identifier = str(entry.get("id", "")).strip()
    if not identifier:
        raise ConfigError(f"[[door]] #{index + 1} has no id")
    return DoorConfig(
        identifier=identifier,
        # Falling back to the id rather than to a generic word: an owner
        # who bothered to call it "left" is better served by seeing
        # "left" than by two doors both displaying "Garage".
        name=str(entry.get("name", "")).strip() or identifier,
        open_seconds=float(entry.get("open_seconds", 12.0)),
        close_seconds=float(entry.get("close_seconds", 11.0)),
        close_grace_seconds=float(entry.get("close_grace_seconds", 5.0)),
        meross=_meross(entry.get("meross"), f"door {identifier!r}"),
        simulated=_simulated(entry.get("simulated")),
        notices=_simulate_notice(entry, f"door {identifier!r}"),
    )


def _legacy_door(raw: dict, bridge: dict) -> DoorConfig:
    """The one door a pre-plural config describes.

    Still read, because a config that names a real opener in [meross] and
    nothing else is every config that existed before doors could be
    plural, and refusing it would take a working garage down to gain
    nothing. What it may no longer do is simulate.
    """
    return DoorConfig(
        identifier="garage",
        name="Garage",
        # travel_seconds is the old single value; honour it for both if a
        # config predates even that split.
        open_seconds=float(
            bridge.get("open_seconds", bridge.get("travel_seconds", 12.0))
        ),
        close_seconds=float(
            bridge.get("close_seconds", bridge.get("travel_seconds", 11.0))
        ),
        close_grace_seconds=float(bridge.get("close_grace_seconds", 5.0)),
        meross=_meross(raw.get("meross"), "[meross]"),
        # No notices: a [bridge] setting is reported by load_config, which
        # sees the section whether or not it produces a door. Saying it
        # here as well would say it twice.
    )


def _simulated(section: dict | None) -> SimulatedConfig | None:
    """Present means simulated, however empty the section is.

    `[door.simulated]` with nothing under it is the ordinary way to write
    one, and is not the same as leaving it out - which is why presence
    rather than a value decides.
    """
    if section is None:
        return None
    return SimulatedConfig(starts_open=bool(section.get("starts_open", False)))


def _meross(section: dict | None, where: str) -> MerossConfig | None:
    if section is None:
        return None
    missing = [
        field
        for field in ("host", "device_key", "device_uuid")
        if not section.get(field)
    ]
    if missing:
        raise ConfigError(f"{where} is missing: {', '.join(missing)}")
    return MerossConfig(
        host=section["host"],
        device_key=section["device_key"],
        device_uuid=section["device_uuid"],
        channel=int(section.get("channel", 0)),
        device_mac=str(section.get("device_mac", "")).strip(),
    )
