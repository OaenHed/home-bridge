"""Find out what the MSG100 actually wants.

The device accepts a TCP connection and then closes it without answering if
it dislikes a request, which gives almost nothing to work from. This tries
the request several ways and reports exactly how each one fails, so the
difference between a bad key, a bad channel and a wrong envelope is visible
rather than guessed at.

Run it on the Pi, with sudo, because it reads the live config:

    sudo /opt/garagebridge/.venv/bin/python -m garagebridge probe

It never prints the device key.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import socket
import time
from pathlib import Path

import httpx

from ..config import BridgeConfig, MerossConfig
from .protocol import NAMESPACE_GARAGE_CONFIG


def _envelope(key: str, namespace: str, method: str, payload: dict, sender: str) -> dict:
    message_id = secrets.token_hex(16)
    timestamp = int(time.time())
    signature = hashlib.md5(f"{message_id}{key}{timestamp}".encode("utf-8")).hexdigest()
    return {
        "header": {
            "messageId": message_id,
            "namespace": namespace,
            "method": method,
            "payloadVersion": 1,
            "from": sender,
            "timestamp": timestamp,
            "timestampMs": 0,
            "sign": signature,
        },
        "payload": payload,
    }


async def _try(label: str, url: str, message: dict) -> bool:
    """Returns True if the device gave us a real answer."""
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(url, json=message)
    except Exception as error:
        # str() on several httpx errors is empty, which is what made the
        # original failure so opaque. repr() always says something.
        print(f"  {label:<34} FAILED  {type(error).__name__}: {error!r}")
        return False

    body = response.text.strip()
    print(f"  {label:<34} HTTP {response.status_code}  {body[:160]}")
    return response.status_code == 200 and body != ""


async def run(
    config: BridgeConfig,
    source: Path | None = None,
    only: str | None = None,
) -> int:
    """Probe one door's opener, or every door that has one.

    A bridge can be configured with several doors and only some of them
    real - a simulated door beside a live one is how a new bay gets tested.
    So this probes the openers it finds and says which door each belongs
    to, rather than assuming the bridge has exactly one.
    """
    # Say which file this came from. There are two config.toml files on the
    # Pi - the live one under /opt and a stale staged copy in the home
    # directory - and running from the wrong directory silently picks the
    # wrong one.
    if source is not None:
        print(f"config read from: {source}")

    doors = [door for door in config.doors if only is None or door.identifier == only]
    if only is not None and not doors:
        print(f"no door called {only!r}. Configured: "
              + ", ".join(door.identifier for door in config.doors))
        return 2

    wired = [door for door in doors if door.meross is not None]
    if not wired:
        print("No [door.meross] section in THAT file - nothing to probe.")
        print("The live config the daemon uses is /opt/garagebridge/config.toml;")
        print("pass it explicitly with --config if this is the staged copy.")
        return 2

    worst = 0
    for door in wired:
        if len(wired) > 1:
            print(f"== {door.identifier} ({door.name}) ==")
        worst = max(worst, await probe_one(door.meross))
        print()
    return worst


async def _door_config(url: str, key: str, sender: str) -> None:
    """Ask the module how long it thinks a door takes.

    A GET. Nothing is commanded and nothing moves - which is the whole
    reason it can be run from a desk.

    WHY IT IS WORTH ASKING. A press that sent `open: 0` four seconds
    after the previous `open: 0` produced no movement at all; the
    identical command twenty-eight seconds later worked. The suspicion
    is that the module treats a state it is already acting on as nothing
    worth repeating, for as long as it believes the door is in transit.
    If that duration is reported here, the window stops being a guess.

    Printed raw rather than parsed. Nobody knows what this firmware
    answers with - the code's own note says a SET on the sibling
    namespace is unverified - and a parser written against a guess would
    turn an unexpected answer into an error message instead of evidence.
    """
    print()
    print("= what the module thinks the door's timing is =")
    print("  (a read - nothing is commanded and nothing moves)")
    message = _envelope(key, NAMESPACE_GARAGE_CONFIG, "GET", {}, sender)
    if not await _try("GarageDoor.Config", url, message):
        print("  no answer. Not every firmware offers this namespace.")


async def probe_one(meross: MerossConfig) -> int:
    host = meross.host
    key = meross.device_key
    uuid = meross.device_uuid
    url = f"http://{host}/config"

    print(f"probing {host}")
    print(f"  key configured  : {'yes (' + str(len(key)) + ' chars)' if key else 'NO - empty!'}")
    print(f"  uuid configured : {'yes' if uuid else 'NO - empty!'}")
    print(f"  channel         : {meross.channel}")
    print()

    print("= reachability =")
    opened = False
    try:
        with socket.create_connection((host, 80), timeout=5):
            opened = True
        print("  tcp/80                             open")
    except Exception as error:
        print(f"  tcp/80                             {type(error).__name__}: {error}")
    if not opened:
        print("\nThe device is not accepting connections. Check it is powered and on wifi.")
        return 1

    print()
    print("= signed requests, several shapes =")
    # The 'from' field is the most likely thing a picky firmware rejects, so
    # vary it while holding everything else constant.
    senders = [
        ("/app/garagebridge/subscribe", "sender: app/garagebridge"),
        (f"/app/{uuid}/subscribe", "sender: app/<uuid>"),
        ("/appliance/garagebridge/subscribe", "sender: appliance/..."),
        ("", "sender: empty"),
    ]
    for sender, label in senders:
        message = _envelope(key, "Appliance.System.All", "GET", {}, sender)
        if await _try(label, url, message):
            print("\n  ^ that one worked. The System.All answer above tells us the")
            print("    firmware version and the channel layout.")
            await _door_config(url, key, sender)
            return 0

    print()
    print("= same again with an EMPTY key =")
    print("  (a device that has never been bound to a cloud account uses '')")
    message = _envelope("", "Appliance.System.All", "GET", {}, "/app/garagebridge/subscribe")
    if await _try("empty key", url, message):
        print("\n  ^ the device is unbound; put device_key = \"\" in the config.")
        return 0

    print()
    print("Nothing answered. The most likely causes, in order:")
    print("  1. The key is from a different Meross account than the one the")
    print("     device is bound to. Re-run fetch-key and compare the uuid it")
    print("     prints against the uuid in the config.")
    print("  2. The firmware has local HTTP control disabled. Meross has been")
    print("     restricting this; newer MSG100 builds may be cloud-only.")
    return 1


def run_probe(config_path: Path, door: str | None = None) -> int:
    from ..config import load_config

    resolved = config_path.resolve()
    return asyncio.run(run(load_config(resolved), source=resolved, only=door))
