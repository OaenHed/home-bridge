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

from ..config import BridgeConfig


from .declaration_error import DeclarationError
from .declared_devices import DeclaredDevices
from .declared_devices import RESERVED_IDS
from .device_spec import DeviceSpec
from .duplicate_device import DuplicateDevice


__all__ = [
    "RESERVED_IDS",
    "DeclarationError",
    "DeclaredDevices",
    "DeviceSpec",
    "DuplicateDevice",
    "specs_from_config",
]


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
