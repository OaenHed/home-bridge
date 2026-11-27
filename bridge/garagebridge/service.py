"""Composition root: builds the object graph and runs it.

Every dependency is handed in through a constructor, so reading this file
tells you the whole shape of the program.
"""

from __future__ import annotations

import asyncio
import logging

import uvicorn

import os
from pathlib import Path

from .api import create_app
from .external_address import ExternalAddress
from .auth import TokenAuthenticator
from .activity import ActivityLog
from .enrolment import EnrolmentPolicy
from .phrase import EnrolmentPhrase
from .tokens import TokenStore
from .config import BridgeConfig
from .controller import DoorController
from .device import DoorDevice, SystemClock
from .meross import MerossLanDoorDevice
from .meross.discovery import FixedHost, MacTrackedHost
from .simulated import SimulatedDoorDevice

LOGGER = logging.getLogger("garagebridge")


def build_device(config: BridgeConfig, clock: SystemClock) -> DoorDevice:
    if config.simulate:
        LOGGER.warning("running against a SIMULATED door - no hardware will move")
        # The simulator runs one speed; the open time is the one that
        # matters, so use it.
        return SimulatedDoorDevice(clock=clock, travel_seconds=config.open_seconds)

    assert config.meross is not None  # guaranteed by BridgeConfig validation

    if config.meross.device_mac:
        LOGGER.info(
            "using Meross device at %s, tracking %s",
            config.meross.host,
            config.meross.device_mac,
        )
        address = MacTrackedHost(
            host=config.meross.host,
            mac=config.meross.device_mac,
            logger=LOGGER.getChild("discovery"),
        )
    else:
        LOGGER.info("using Meross device at %s", config.meross.host)
        address = FixedHost(config.meross.host)

    return MerossLanDoorDevice(
        address=address,
        device_key=config.meross.device_key,
        device_uuid=config.meross.device_uuid,
        channel=config.meross.channel,
        logger=LOGGER.getChild("meross"),
    )


async def run(config: BridgeConfig) -> None:
    clock = SystemClock()
    device = build_device(config, clock)
    controller = DoorController(
        device=device,
        clock=clock,
        open_seconds=config.open_seconds,
        close_seconds=config.close_seconds,
        close_grace_seconds=config.close_grace_seconds,
        logger=LOGGER.getChild("door"),
    )
    # The shared token from config is adopted as an ordinary device entry
    # so that anything already holding it keeps working the moment this
    # starts matching against the store instead. Revoke it once every
    # device has enrolled.
    store = TokenStore(_token_store_path(config))
    store.adopt("legacy shared token", config.api_token)
    LOGGER.info("%d device token(s) enrolled", len(store.devices))

    # Beside the device tokens, in the writable state directory - the
    # install is read-only to the service on purpose, so a phrase in
    # config.toml could only ever be changed with sudo and a restart.
    phrase = EnrolmentPhrase(
        _token_store_path(config).with_name("phrase.json"),
        seed=config.enrol_challenge,
    )
    if phrase.is_claimed:
        LOGGER.info("enrolment requires the phrase")
    else:
        LOGGER.info("bridge is UNCLAIMED - visit /admin on the house network")

    activity = ActivityLog(_token_store_path(config).with_name("activity.json"))

    # Where this bridge believes it can be reached from outside the house.
    # The port is set once from the admin page and persists; the IP is
    # never written by hand - see external_address.py for why only three
    # moments ever refresh it.
    external_address = ExternalAddress(
        _token_store_path(config).with_name("external_address.json")
    )
    external_address.start_background_refresh()

    app = create_app(
        controller,
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(list(config.enrol_networks), phrase),
        phrase,
        activity,
        external_address,
    )

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=config.bind_host,
            port=config.bind_port,
            log_level="info",
            access_log=False,
        )
    )

    # Polling is off by default, and the default is the right one.
    #
    # The controller reads the sensor at the top of every request - both
    # GET /api/door and, crucially, before every press - so the reading
    # that any decision is made on is always fresh. A background loop on
    # top of that adds nothing a caller can observe; it only adds traffic
    # to an MSG100 that has already proven unreliable.
    #
    # What it DOES cost: a close that fails while nobody is looking is
    # noticed late, at the next read, rather than logged when it happens.
    # Nobody is looking, so nobody is told either way - but set
    # poll_seconds if you want that in the journal.
    poller = None
    if config.poll_seconds > 0:
        LOGGER.info("polling every %ss", config.poll_seconds)
        poller = asyncio.create_task(controller.run_polling(config.poll_seconds))

    try:
        LOGGER.info("listening on %s:%s", config.bind_host, config.bind_port)
        await server.serve()
    finally:
        if poller is not None:
            poller.cancel()
            try:
                await poller
            except asyncio.CancelledError:
                pass
        closer = getattr(device, "aclose", None)
        if closer is not None:
            await closer()
        await external_address.aclose()


def _token_store_path(config: BridgeConfig) -> Path:
    """Where the enrolled devices are kept.

    Under systemd the install directory is read-only on purpose
    (ProtectSystem=strict), so state cannot live beside the config. systemd
    hands us a writable directory of our own in $STATE_DIRECTORY - that is
    what StateDirectory= in the unit is for - and it survives redeploys,
    which an install directory does not.

    Outside systemd, beside the config file, which is what a developer
    running this by hand expects.
    """
    if config.token_store:
        return Path(config.token_store)

    state = os.environ.get("STATE_DIRECTORY", "").split(":")[0]
    if state:
        return Path(state) / "devices.json"

    if config.source_path:
        return Path(config.source_path).resolve().parent / "devices.json"
    return Path("devices.json")
