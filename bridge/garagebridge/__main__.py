from __future__ import annotations

import argparse
import asyncio
import logging
import secrets
import sys
from pathlib import Path

from .config import ConfigError, load_config
from .meross.keyfetch import run_fetch_key
from .meross.probe import run_probe
from .service import run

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

    probe = commands.add_parser(
        "probe", help="diagnose why the Meross device is not answering"
    )
    probe.add_argument("--config", type=Path, default=DEFAULT_CONFIG)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "new-token":
        print(secrets.token_urlsafe(32))
        return 0

    if args.command == "fetch-key":
        return run_fetch_key(args.region, args.show_key)

    if args.command == "probe":
        return run_probe(args.config)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    try:
        config = load_config(args.config)
    except ConfigError as error:
        print(f"configuration problem: {error}", file=sys.stderr)
        return 2

    try:
        asyncio.run(run(config))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
