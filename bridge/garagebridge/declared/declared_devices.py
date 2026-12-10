"""The devices on file, which outlive any one run.

Its family, and why it is shaped this way, is in garagebridge.declared.
"""

from __future__ import annotations

from ..activity.the_bridge_itself import TheBridgeItself


import json
import re
from pathlib import Path
from .declaration_error import DeclarationError
from .device_spec import DeviceSpec
from .duplicate_device import DuplicateDevice


# Ids that are not a device's to take. The bridge files its own events
# against "bridge", and a door with that id would be indistinguishable
# from them in the activity log.
RESERVED_IDS = frozenset({TheBridgeItself.IDENTIFIER})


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
