from __future__ import annotations

import argparse
import asyncio
import logging
import os
import secrets
import sys
from pathlib import Path

from .admin_page import ADMIN_PATH, AdminPage
from .config import ConfigError, load_config

# Nothing heavier is imported at module level on purpose. `check-config`
# answers "will the bridge accept this file", and a deploy script asks it
# BEFORE restarting anything - so it must not need fastapi, uvicorn or
# httpx to be importable. The branches that do need them import them.
# A validator that cannot run on a machine with a half-built venv is a
# validator nobody can use at the moment they need it most.

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.toml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="garagebridge")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("run", help="run the bridge")
    serve.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    serve.add_argument("--verbose", action="store_true")

    key = commands.add_parser("fetch-key", help="one-time Meross key retrieval")
    key.add_argument("--region", default="us", help="us, eu or ap")
    # Off by default: the key is per-ACCOUNT, so replacing a device does not
    # change it, and printing it would put the one real credential into
    # scrollback for a run that only needed a uuid.
    key.add_argument(
        "--show-key",
        action="store_true",
        help="also print the account key (a secret - usually unnecessary)",
    )

    commands.add_parser("new-token", help="generate an API token for config.toml")

    check = commands.add_parser(
        "check-config", help="will the bridge accept this config file?"
    )
    check.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    check.add_argument(
        "--store",
        type=Path,
        default=None,
        help="the declared devices to check too "
        "(/var/lib/garagebridge/catalogue.json on the Pi)",
    )

    imported = commands.add_parser(
        "import-doors",
        help="one-time: turn [[door]] sections into declared devices",
    )
    imported.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    # Explicit, because $STATE_DIRECTORY is set for the service and not
    # for the shell somebody runs this in - computing it here would write
    # a file next to the config, which the service never reads.
    imported.add_argument(
        "--store",
        type=Path,
        default=None,
        help="where the declared devices live "
        "(/var/lib/garagebridge/catalogue.json on the Pi)",
    )

    probe = commands.add_parser(
        "probe", help="diagnose why the Meross device is not answering"
    )
    probe.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    probe.add_argument(
        "--door",
        default=None,
        help="probe only this door's opener (default: all of them)",
    )
    probe.add_argument(
        "--store",
        type=Path,
        default=None,
        help="where the declared devices live "
        "(/var/lib/garagebridge/catalogue.json on the Pi)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "new-token":
        print(secrets.token_urlsafe(32))
        return 0

    if args.command == "check-config":
        return run_check(args.config, args.store)

    if args.command == "import-doors":
        return run_import(args.config, args.store)

    if args.command == "fetch-key":
        from .meross.keyfetch import run_fetch_key

        return run_fetch_key(args.region, args.show_key)

    if args.command == "probe":
        from .meross.probe import run_probe

        return run_probe(args.config, args.door, args.store)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    try:
        config = load_config(args.config)
    except ConfigError as error:
        print(f"configuration problem: {error}", file=sys.stderr)
        return 2

    from .service import run

    try:
        asyncio.run(run(config))
    except KeyboardInterrupt:
        pass
    return 0


def run_import(config_path: Path, store_path: Path | None) -> int:
    """Turn an older config's [[door]] sections into declared devices.

    Run by a person, once, and by nothing else ever. The service does not
    do this at startup and must not: a migration that can happen by
    itself can happen twice, and the second time it would be putting back
    a door somebody had deliberately removed. The emptiness of the device
    list is not evidence that an import is wanted - it is also exactly
    what a bridge looks like after its last door is deleted.

    So this refuses a store that already has anything in it. There is no
    merge, no "add the missing ones", no flag recording that it ran. It
    either populates an empty list or declines and changes nothing.
    """
    # Nothing from service.py: that module imports fastapi and
    # uvicorn, and this command has to run under the system python on
    # a Pi where only the service's own venv has them.
    from .config import state_file
    from .declared import DeclarationError, DeclaredDevices, specs_from_config

    try:
        config = load_config(config_path)
    except ConfigError as error:
        print(f"configuration problem: {error}", file=sys.stderr)
        return 2

    path = store_path or state_file(config, "catalogue.json")
    try:
        store = DeclaredDevices(path)
    except DeclarationError as error:
        print(f"{error}", file=sys.stderr)
        return 1

    print(f"    config  : {config_path}")
    print(f"    store   : {path}")

    if len(store):
        # Not an error worth a non-zero exit on its own terms - but it
        # must not look like it worked.
        print(
            f"    REFUSED : {len(store)} device(s) already declared. This "
            "only ever populates an empty list,",
            file=sys.stderr,
        )
        print(
            "              so it cannot undo a removal or double up a door.",
            file=sys.stderr,
        )
        return 1

    specs = specs_from_config(config)
    if not specs:
        print("    nothing to import - that config declares no doors")
        return 0

    for spec in specs:
        store.add(spec)
        print(f"    imported: {spec.identifier} ({spec.name}) - {spec.model}")

    owner = _hand_to_the_directorys_owner(path)
    if owner:
        print(f"    owner   : {owner}")

    print()
    print("    Delete the [[door]] sections from the config now: they are")
    print("    not read any more, and leaving them is misleading.")
    return 0


def _hand_to_the_directorys_owner(path: Path) -> str:
    """Give the new file to whoever owns the directory it went into.

    This command is run with sudo, because the state directory belongs to
    the service account and the config is root-only. A file root creates
    in there stays root's, and the service - running as `garagebridge`,
    deliberately unprivileged - then cannot read its own device list. It
    would start, find nothing, and answer 404 to every press, having been
    handed a perfectly good file it has no right to open.

    The directory's owner is the right answer and needs no flag: systemd
    created it for the service, so whoever owns it is who should own what
    goes in it.

    Returns a description for the caller to print, or "" when there was
    nothing to do - already the right owner, or a platform without
    POSIX ownership at all.
    """
    if not hasattr(os, "chown"):
        return ""
    directory = path.parent.stat()
    current = path.stat()
    if (current.st_uid, current.st_gid) == (directory.st_uid, directory.st_gid):
        return ""
    try:
        os.chown(path, directory.st_uid, directory.st_gid)
    except PermissionError:
        # Not root, and not already the owner. Say so rather than leaving
        # it to be discovered as a service that starts with no devices.
        print(
            f"    WARNING : {path} is owned by uid {current.st_uid}, but "
            f"{path.parent} belongs to uid {directory.st_uid}. The service "
            "may not be able to read it - chown it by hand.",
            file=sys.stderr,
        )
        return ""
    return f"uid {directory.st_uid}, gid {directory.st_gid} (from {path.parent})"


def run_check(path: Path, store_path: Path | None = None) -> int:
    """Read the config AND the declared devices, and change nothing.

    What a deploy runs before it restarts anything. A TOML parse was the
    old gate and it was not enough: a file can parse perfectly and still
    be a config this bridge refuses - a retired setting, a door with no
    opener, a token too short to be one. Those used to be found by the
    service failing to come up, four screens deep in journalctl, with the
    garage already unanswerable.

    It prints what it found rather than only whether it liked it, because
    the thing somebody actually wants to know after a hand edit is which
    door is real.
    """
    try:
        config = load_config(path)
    except ConfigError as error:
        print(f"config REFUSED - {path}", file=sys.stderr)
        print(f"  {error}", file=sys.stderr)
        return 2

    for notice in config.notices:
        # Printed before the summary, because a setting that is no longer
        # read is the thing somebody most needs to see and least expects.
        print(f"    NOTE    : {notice}")
    print(f"    config  : {path}")
    print(f"    bind    : {config.bind_host}:{config.bind_port}")
    # The thing somebody wants immediately after a deploy, and the one
    # fact the bind line cannot give them: 0.0.0.0 is not a URL. Printed
    # by the code that owns the config rather than grepped back out of
    # the file by the deploy script.
    admin = AdminPage(config.bind_host, config.bind_port, ADMIN_PATH)
    print(f"    admin   : {admin.describe()}")
    print(f"    polling : {config.poll_seconds} (0 = only when asked)")
    for door in config.doors:
        # Doors in config.toml are not run - they are only importable.
        # Said plainly, because a line that looks like a live door and is
        # not would be worse than no line.
        print(
            f"    unused  : [[door]] {door.identifier} ({door.name}) "
            f"- {door.opener_summary} - import it or delete it"
        )
    return _report_devices(config, store_path)


def _report_devices(config, store_path: Path | None) -> int:
    """What this bridge will actually control, from the declared list.

    Checked here because it is checked by the SERVICE at startup, and a
    file it refuses is a service that will not come up. The deploy's gate
    is only worth having if it covers everything that can stop the thing
    from starting - the config used to be all of that, and is not any
    more.

    Also the answer to "what did I just deploy", which the banner stopped
    being able to say once devices left config.toml.
    """
    from .declared import DeclarationError, DeclaredDevices
    from .config import state_file

    path = store_path or state_file(config, "catalogue.json")
    try:
        declared = DeclaredDevices(path)
    except DeclarationError as error:
        print(f"devices REFUSED - {error}", file=sys.stderr)
        return 2

    print(f"    devices : {path}")
    if not len(declared):
        # Not a failure: a bridge that has not been given a device yet is
        # a perfectly good bridge. It is worth saying, because the symptom
        # otherwise is a 404 on every press.
        print("              none yet - add one on the admin page")
    for spec in declared.devices:
        print(f"    device  : {spec.identifier} ({spec.name}) - {spec.model}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
