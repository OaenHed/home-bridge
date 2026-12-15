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

from .activity import ActivityLog
from .admin_page import ADMIN_PATH, AdminPage
from .api import create_app
from .bridge_announcement import BridgeAnnouncement
from .catalogue import Catalogue
from .config import BridgeConfig, state_file
from .declared import DeclaredDevices, specs_from_config
from .device import SystemClock
from .drivers import DeviceTypes, UnknownModel
from .enrolment_policy import EnrolmentPolicy
from .external_address import ExternalAddress
from .iot import IoTDevice
from .phrase import EnrolmentPhrase
from .revision import Revision
from .simulated import SimulatedDoorDriver
from .token_authenticator import TokenAuthenticator
from .tokens import TokenStore
from .meross.meross_door_driver import MerossDoorDriver

LOGGER = logging.getLogger("garagebridge")


def build_device_types(clock: SystemClock) -> DeviceTypes:
    """Every product this build can drive, in the order a page offers them.

    The registry is written out here rather than filled in by import side
    effects, so this list IS the answer to "what can this bridge control" -
    readable, and replaceable by a test.

    Real hardware first, the simulator last. Somebody adding their actual
    garage door should not have to scroll past a fake one.
    """
    return DeviceTypes(
        [
            MerossDoorDriver(clock, LOGGER),
            SimulatedDoorDriver(clock, LOGGER),
        ]
    )


def build_catalogue(
    types: DeviceTypes,
    declared: DeclaredDevices,
) -> Catalogue:
    """Every declared device, built.

    A device whose model this build does not know is LOGGED AND SKIPPED
    rather than fatal. That happens when the code is rolled back under a
    newer declaration file, and refusing to start would take every other
    door down with the one that cannot be built.
    """
    devices: list[IoTDevice] = []
    for spec in declared.devices:
        try:
            devices.append(types.build(spec))
        except UnknownModel:
            LOGGER.error(
                "device %s names model %r, which this build cannot drive - skipped",
                spec.identifier,
                spec.model,
            )
    LOGGER.info(
        "%d device(s): %s",
        len(devices),
        ", ".join(f"{d.identifier} ({d.kind})" for d in devices) or "none",
    )
    return Catalogue(devices)


# build_door, build_meross_device and build_doors lived here and are gone.
# Each of them read a DoorConfig, which is no longer where devices come
# from: the owner declares them on the admin page, the declarations are
# saved, and a driver builds each one (see build_catalogue above). The
# address-resolution branch that used to be in build_meross_device now
# sits in the Meross driver, beside the code that uses the address.


async def keep_warm(device: IoTDevice, interval_seconds: float) -> None:
    """Ask one device about itself, forever, on a schedule.

    Written in terms of report() rather than a door's refresh(), so it
    needs to know nothing about what it is polling - "tell me about
    yourself" is the one question every device answers. It used to be
    DoorController.run_polling, which meant polling was a thing only
    doors could have.

    The answer is discarded on purpose. The point is the side effect:
    the door's inference moves on, and a close that failed while nobody
    was watching reaches the journal when it happens rather than at the
    next read. Nothing here is what a caller reads - every request takes
    its own fresh reading.

    A failure is logged and the loop continues. The next interval may
    well succeed, and a poller that died on the first timeout would take
    the journal's only unattended witness with it.
    """
    while True:
        try:
            await device.report()
        except Exception:
            LOGGER.exception("poll of %s failed", device.identifier)
        await asyncio.sleep(interval_seconds)


async def run(config: BridgeConfig) -> None:
    # WHICH CODE THIS IS, first line of every run.
    #
    # The journal is the only part of a deployed bridge readable without
    # root - /opt belongs to the service account and sudo on the Pi
    # wants a password - so this is the one place the answer can live.
    # Without it, "is the fix deployed?" is answered by staging
    # timestamps and inference, which is guessing about a thing attached
    # to a garage door.
    #
    # The spacing used to be printed here, as one figure for the whole
    # bridge. It is not one figure any more - it belongs to whatever is
    # on the end of each wire - so each door now says its own on the way
    # up, under its own logger. Same question, answerable per door
    # instead of answered wrongly for all of them. See DoorController.
    LOGGER.info(
        "garagebridge starting: %s",
        Revision(Path(__file__).resolve().parents[1] / "REVISION").describe(),
    )

    # Said once, at startup, where somebody reading the journal to find
    # out why a setting had no effect will find it.
    for notice in config.notices:
        LOGGER.warning("%s", notice)

    clock = SystemClock()
    types = build_device_types(clock)

    # The devices the owner declared, and the ONLY source of them. This
    # service never creates a device: not from config, not from a
    # template, not from anything it carries. That is what makes removing
    # one final - there is no second source that could put it back.
    #
    # An older config.toml is migrated by `python -m garagebridge
    # import-doors`, which somebody runs. Doing it here at startup was
    # wrong in a way worth remembering: it fired whenever this file was
    # empty, and empty is also what a bridge looks like the moment its
    # last door is deleted.
    declared = DeclaredDevices(state_file(config, "catalogue.json"))

    if config.doors:
        LOGGER.warning(
            "%s still declares %d door(s) in [[door]] sections, which are "
            "NOT read - devices live in %s and are edited on the admin "
            "page. Import them once with: python -m garagebridge "
            "import-doors --store %s",
            config.source_path or "the config file",
            len(config.doors),
            declared.path,
            declared.path,
        )

    catalogue = build_catalogue(types, declared)
    if not len(catalogue):
        # Loud, because a bridge with no devices starts perfectly happily
        # and then answers 404 to every press.
        LOGGER.warning(
            "no devices declared - add one on the admin page, or import "
            "an older config with: python -m garagebridge import-doors "
            "--store %s",
            declared.path,
        )
    # The shared token from config is adopted as an ordinary device entry
    # so that anything already holding it keeps working the moment this
    # starts matching against the store instead. Revoke it once every
    # device has enrolled.
    store = TokenStore(state_file(config))
    store.adopt("legacy shared token", config.api_token)
    LOGGER.info("%d device token(s) enrolled", len(store.devices))

    # Beside the device tokens, in the writable state directory - the
    # install is read-only to the service on purpose, so a phrase in
    # config.toml could only ever be changed with sudo and a restart.
    phrase = EnrolmentPhrase(
        state_file(config, "phrase.json"),
        seed=config.enrol_challenge,
    )
    if phrase.is_claimed:
        LOGGER.info("enrolment requires the phrase")
    else:
        LOGGER.info("bridge is UNCLAIMED - claim it on the admin page")

    # Said at startup because "0.0.0.0:8420" is not something anybody can
    # type into a browser, and the page is the first thing wanted after a
    # deploy - to claim the bridge, enrol a device, or prune the ones that
    # have accumulated. Logged next to the claim status, which is the line
    # that most often sends somebody looking for it.
    LOGGER.info(
        "admin page: %s",
        AdminPage(config.bind_host, config.bind_port, ADMIN_PATH).describe(),
    )

    # And said to the LAN, so that a client does not have to be told an
    # address by hand - the one step in setting this up that nothing can
    # check for a person. See announce.py; it never raises and never
    # stops the bridge.
    announcement = BridgeAnnouncement(config.bind_host, config.bind_port)
    await announcement.start()

    activity = ActivityLog(state_file(config, "activity.json"))

    # Where this bridge believes it can be reached from outside the house.
    # The port is set once from the admin page and persists; the IP is
    # never written by hand - see external_address.py for why only three
    # moments ever refresh it.
    external_address = ExternalAddress(
        state_file(config, "external_address.json")
    )
    external_address.start_background_refresh()

    app = create_app(
        catalogue,
        TokenAuthenticator(store),
        store,
        EnrolmentPolicy(list(config.enrol_networks), phrase),
        phrase,
        activity,
        external_address,
        types,
        declared,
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
    # GET /api/door/{id} and, crucially, before every press - so the reading
    # that any decision is made on is always fresh. A background loop on
    # top of that adds nothing a caller can observe; it only adds traffic
    # to an MSG100 that has already proven unreliable.
    #
    # What it DOES cost: a close that fails while nobody is looking is
    # noticed late, at the next read, rather than logged when it happens.
    # Nobody is looking, so nobody is told either way - but set
    # poll_seconds if you want that in the journal.
    # One loop per DEVICE when it is on at all: two openers are separate
    # radios, and a single loop would have to pick an order and make the
    # last one wait on the first. Over the catalogue rather than over the
    # doors, so a lock added later is kept warm by the same three lines.
    pollers = []
    if config.poll_seconds > 0:
        LOGGER.info("polling every %ss", config.poll_seconds)
        pollers = [
            asyncio.create_task(keep_warm(device, config.poll_seconds))
            for device in catalogue.devices
        ]

    try:
        LOGGER.info("listening on %s:%s", config.bind_host, config.bind_port)
        await server.serve()
    finally:
        for poller in pollers:
            poller.cancel()
            try:
                await poller
            except asyncio.CancelledError:
                pass
        await announcement.aclose()
        await catalogue.aclose()
        await external_address.aclose()
