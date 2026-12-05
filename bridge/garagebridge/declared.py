"""The devices the owner has declared, as saved on disk.

Config used to be the answer to "which devices exist", which meant adding a
door was a hand-edited TOML file, a `sudo nano`, and a restart - and the one
mistake that file can make is the dangerous one, as a `simulate = true`
sitting over a real opener proved. So the list lives here instead, written
by the admin page, and the bridge loads it while running.

**Why not config.toml.** The service cannot write it. The unit runs
ProtectSystem=strict and the file is root-owned 0600, both deliberately -
the install is read-only to the thing it installs. systemd hands the service
a writable directory of its own instead, which is where the device tokens,
the enrolment phrase and the activity log already live, and it survives a
redeploy. This belongs beside them.

**Secrets live in here**, so the file is 0600 and written the same way the
token store writes: to a temporary file, chmod'd, then renamed over the
original. A half-written device list is a bridge that loses a door.

**Corruption is fatal, on purpose**, which is the opposite of the activity
log's rule. A log that cannot be read costs history; a device list that
cannot be read costs the garage - and silently, because a bridge with no
doors starts perfectly happily and then answers 404 to everything. Better to
refuse and say why, where systemd and the deploy's own config check will
both show it.

**Nothing but this file decides what exists, and nothing writes it except
the admin page.** The service does not create devices - not from config, not
from a template, not from a list it carries. That is what makes a deletion
final: there is no second source that could put a door back, so a door the
owner removed cannot return.

An older config.toml is migrated by a command somebody RUNS - see
`import-doors` - and never by the service at startup. Importing on start
once looked reasonable and was wrong twice over: it fired again whenever
this file was empty, which is also what a bridge looks like after its last
door is deleted, and it would fire again on a restored backup or a wiped
state directory. A migration that can happen by itself can happen twice.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .activity import TheBridgeItself
from .config import BridgeConfig


class DeclarationError(Exception):
    """The saved device list cannot be used as it stands."""


class DuplicateDevice(Exception):
    """Something already answers to that id."""


# Ids that are not a device's to take. The bridge files its own events
# against "bridge", and a door with that id would be indistinguishable
# from them in the activity log.
RESERVED_IDS = frozenset({TheBridgeItself.IDENTIFIER})


@dataclass(frozen=True)
class DeviceSpec:
    """One declared device: who it is, what builds it, what it was told.

    `model` is a driver's key, not a class name - the string that decides
    which code gets handed the values. Stored rather than inferred so that
    two drivers can offer the same fields without the file becoming
    ambiguous.

    `values` have already been through the driver's own fields, so
    everything in here is a value some field accepted. Nothing validates
    on the way out.
    """

    identifier: str
    name: str
    model: str
    values: dict

    def stored(self) -> dict:
        """The on-disk form, SECRETS AND ALL.

        Named to be hard to mistake for a response body. Anything going to
        a client or a page goes through the driver's field set, which knows
        which values may never be read back - see FieldSet.without_secrets.
        """
        return {
            "id": self.identifier,
            "name": self.name,
            "model": self.model,
            "values": dict(self.values),
        }

    @classmethod
    def from_stored(cls, entry: dict) -> "DeviceSpec":
        try:
            identifier = str(entry["id"])
            name = str(entry["name"])
            model = str(entry["model"])
            values = entry.get("values") or {}
        except (KeyError, TypeError) as missing:
            raise DeclarationError(f"a device entry is incomplete: {missing}") from None
        if not isinstance(values, dict):
            raise DeclarationError(f"device {identifier!r} has malformed values")
        return cls(identifier=identifier, name=name, model=model, values=values)


def specs_from_config(config: BridgeConfig) -> list[DeviceSpec]:
    """The doors an old config.toml declares, as declarations.

    Used by `import-doors`, which a person runs once, and by nothing that
    runs on its own. It is the only place that maps config keys onto
    driver fields, and it exists so nobody has to retype a device key
    into a web page to keep the door they already had.

    The model keys are spelled out here because this is the composition
    root and a migration is exactly the kind of thing that names
    concretes.
    """
    specs: list[DeviceSpec] = []
    for door in config.doors:
        values: dict = {
            "open_seconds": door.open_seconds,
            "close_seconds": door.close_seconds,
            "close_grace_seconds": door.close_grace_seconds,
        }
        if door.meross is not None:
            model = "meross.msg100"
            values.update(
                host=door.meross.host,
                device_key=door.meross.device_key,
                device_uuid=door.meross.device_uuid,
                channel=door.meross.channel,
            )
            # device_mac is deliberately not carried across. The driver
            # reads the MAC out of the uuid now, so a stored one would be
            # a second answer to a question that already has one - and
            # the config's copy was typed by a person.
        else:
            model = "simulation.door"
            values["starts_open"] = bool(
                door.simulated is not None and door.simulated.starts_open
            )
        specs.append(
            DeviceSpec(
                identifier=door.identifier,
                name=door.name,
                model=model,
                values=values,
            )
        )
    return specs


class DeclaredDevices:
    """The saved list, and the only thing that writes it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._specs: list[DeviceSpec] = []
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as error:
            # See the module note: losing this list silently is worse than
            # not starting. The path is named because there are two files
            # on a Pi that look like this one.
            raise DeclarationError(f"{self._path} cannot be read: {error}") from None
        entries = raw.get("devices")
        if entries is None:
            raise DeclarationError(f"{self._path} has no devices list")
        self._specs = [DeviceSpec.from_stored(entry) for entry in entries]
        self._refuse_duplicates()

    def _refuse_duplicates(self) -> None:
        seen: set[str] = set()
        for spec in self._specs:
            if spec.identifier in seen:
                raise DeclarationError(
                    f"two devices share the id {spec.identifier!r}"
                )
            seen.add(spec.identifier)

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"devices": [spec.stored() for spec in self._specs]}
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        # Before the rename, not after: there is no moment where the real
        # file exists with the wrong mode. It holds a Meross device key.
        temporary.chmod(0o600)
        temporary.replace(self._path)

    def __len__(self) -> int:
        return len(self._specs)

    @property
    def path(self) -> Path:
        """Where this is kept. Printed, so advice can name the real file.

        There are several files on a Pi that look like this one, and a
        message telling somebody to edit "the device list" sends them to
        the wrong one.
        """
        return self._path

    @property
    def devices(self) -> tuple[DeviceSpec, ...]:
        """In the order declared, which is the order screens offer them."""
        return tuple(self._specs)

    def find(self, identifier: str) -> DeviceSpec | None:
        for spec in self._specs:
            if spec.identifier == identifier:
                return spec
        return None

    def add(self, spec: DeviceSpec) -> DeviceSpec:
        if spec.identifier in RESERVED_IDS:
            raise DuplicateDevice(f"{spec.identifier!r} is reserved")
        if self.find(spec.identifier) is not None:
            raise DuplicateDevice(spec.identifier)
        self._specs.append(spec)
        self._save()
        return spec

    def replace(self, spec: DeviceSpec) -> DeviceSpec:
        """Put a changed device back, in the place it already held.

        In place on purpose: the order devices were added is the order
        screens offer them, and editing a name is not a reason for a
        door to jump to the bottom of somebody's list.

        The id is not part of what can change. It is in the routes, the
        activity log and whatever every client stored against it, which
        is exactly why a NAME is editable and an id is not.
        """
        for index, existing in enumerate(self._specs):
            if existing.identifier == spec.identifier:
                self._specs[index] = spec
                self._save()
                return spec
        raise DuplicateDevice(f"no device {spec.identifier!r} to replace")

    def remove(self, identifier: str) -> bool:
        """True if something went. False is not an error - see the API,
        which turns it into a 404 rather than pretending."""
        remaining = [s for s in self._specs if s.identifier != identifier]
        if len(remaining) == len(self._specs):
            return False
        self._specs = remaining
        self._save()
        return True

    def identifier_for(self, name: str) -> str:
        """A stable id for a new device, derived from what it is called.

        The owner names it; the id follows and then never moves. Renaming
        "Garage" to "Left bay" must not change the id, because the id is
        in the routes, the activity log and whatever every client stored
        against it - which is why the page offers no way to edit one.

        Numbered when taken, so two doors both called "Garage" are
        `garage` and `garage-2` rather than a refusal the owner has to
        work around by inventing a name they did not want.
        """
        base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
        if not base:
            # Nothing usable in the name - an owner who called a door "!!"
            # still gets a working id rather than an error about slugs.
            base = "device"
        candidate = base
        suffix = 1
        while candidate in RESERVED_IDS or self.find(candidate) is not None:
            suffix += 1
            candidate = f"{base}-{suffix}"
        return candidate
