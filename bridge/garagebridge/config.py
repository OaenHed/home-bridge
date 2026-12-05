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
class SimulatedConfig:
    """A door with no hardware behind it.

    Its own kind of opener rather than a flag on a real one. `simulate =
    true` used to be a property OF a door, which meant the only way to
    get a fake was to tell the real door it was pretend - and the real
    door's entry, opener and all, stayed exactly where it was. One stray
    line and the garage was a simulation with the relay still wired up.

    A simulated door is now a separate [[door]] with its own id, and the
    real door's entry only ever describes the real door.
    """

    # Which state it is found in. A bridge offering several simulated
    # doors can show a client an open tile and a closed one at once,
    # which is the point of being able to say this at all.
    starts_open: bool = False


@dataclass(frozen=True)
class DoorConfig:
    """One door. There can be any number of these.

    A double garage with two openers is the ordinary case rather than the
    exotic one - a single opener across a double-wide bay is the oddity.
    Nothing here is shared between doors: two openers on one wall can have
    genuinely different travel times, and one can be simulated while the
    other is real, which is how a new door gets tested beside a live one.

    Exactly one opener section, and it says which kind: [door.meross] for
    the real thing, [door.simulated] for one with nothing attached. Not a
    default and not a flag - an absent section is refused, because a
    missing or mistyped [door.meross] that fell back to a simulation
    would leave somebody pressing a tile at a door that never moves.
    """

    # Stable, and the key everything else references - routes, the
    # activity log, whatever a client files against it. Renaming the door
    # changes `name`, never this.
    identifier: str
    name: str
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
    # Exactly one of these. Which one is present is what kind of opener
    # this door has; there is no third state and no default.
    meross: MerossConfig | None = None
    simulated: SimulatedConfig | None = None
    # Anything true of this entry that somebody should hear about but
    # which is not bad enough to refuse - a setting that is no longer
    # read, say. Carried as data rather than logged from the loader,
    # because this file is a value and the caller decides where its
    # complaints are shown: the journal on startup, stdout for
    # check-config.
    notices: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.identifier:
            raise ConfigError("every door needs an id")
        openers = [
            name
            for name, section in (
                ("[door.meross]", self.meross),
                ("[door.simulated]", self.simulated),
            )
            if section is not None
        ]
        if not openers:
            raise ConfigError(
                f"door {self.identifier!r} has no opener: give it a "
                "[door.meross] section, or a [door.simulated] one for a "
                "door with no hardware"
            )
        if len(openers) > 1:
            # Honouring one and ignoring the other would mean a door
            # whose behaviour depends on which section this file happens
            # to check first.
            raise ConfigError(
                f"door {self.identifier!r} names two openers "
                f"({' and '.join(openers)}) - a door has one"
            )

    @property
    def opener_summary(self) -> str:
        """What this door is wired to, safe to print.

        Deliberately never the device key. This goes on a terminal during
        a deploy and into whatever scrolls back from it, and the key is
        the one credential the Meross cloud account has.
        """
        if self.meross is not None:
            return f"meross {self.meross.host} channel {self.meross.channel}"
        return "simulated"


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
