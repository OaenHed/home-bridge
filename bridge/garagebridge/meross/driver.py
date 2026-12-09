"""The Meross MSG100, as something the admin page can offer to add.

The fields are here, beside the code that uses them, because they are facts
about this product and nothing else: its API needs a host, an account key, a
device uuid and a channel, and none of that is true of a garage door in
general. A second opener brand will declare its own and share none of these.

This is also the only place that decides HOW the address is resolved - a
pinned host, or a MAC the bridge re-finds when DHCP moves the device. That
used to be a branch in the composition root, which meant the knowledge of
what `device_mac` is for sat one module away from the code that uses it.
"""

from __future__ import annotations

import asyncio
import logging

import httpx

# detect_lan_address lives with the admin page because that is what first
# needed it; it answers "which network is this bridge on", which is the
# same question a search of that network has to start from.
from ..adminpage import detect_lan_address
from ..controller import (
    DEFAULT_CLOSE_GRACE_SECONDS,
    DEFAULT_MODULE_WINDOW_SECONDS,
    DoorController,
)
from ..declared import DeviceSpec
from ..device import Clock
from ..drivers import DeviceDriver, Found
from ..drivers import FetchFailed, UnknownFetch
from ..fields import INTEGER, NUMBER, SECRET, Field, FieldFetch, FieldSet
from ..garagedoor import DOOR_FIELDS, GarageDoor
from ..iot import IoTDevice
from .discovery import FixedHost, MacTrackedHost, NeighbourTable, provoke_arp
from .lan_device import SAME_NETWORK, MerossLanDoorDevice
from .protocol import NAMESPACE_SYSTEM_ALL, MerossEnvelope

# Signed with this when nobody has entered a key yet. A Meross device
# answers a well-formed envelope whatever the signature says - with
# method ERROR and its own uuid in the header - which is what makes
# finding one possible before any credential exists. An UNSIGNED request
# is dropped without a reply, so there has to be something here.
UNSIGNABLE = "no-key-entered-yet"

# Names the one fetch this driver offers. Declared on the field that
# needs it and passed back when the button is pressed.
ACCOUNT_KEY_FETCH = "meross.account-key"

# The bottom of the chain: identity, then the door's travel times, then
# these. A future second Meross product would put the three credentials in
# a level of their own between DOOR_FIELDS and itself and keep `channel`
# here; nothing else would move.
MSG100_FIELDS: FieldSet = DOOR_FIELDS.extend(
    Field(
        name="host",
        label="Address on the LAN",
        # Established by the search, not typed. See Field.discovered.
        discovered=True,
        placeholder="192.168.1.50",
        help="The address the MSG100 has on your network. Give it a DHCP "
        "reservation on the router, or fill in the MAC below and the "
        "bridge will re-find it when the address moves.",
    ),
    Field(
        name="device_key",
        # Named for what it actually is. It belongs to the Meross
        # ACCOUNT - every device paired on that account verifies the
        # same string - not to any one opener.
        label="Meross account key",
        kind=SECRET,
        # No placeholder. It is 32 hex characters and an example would
        # only look like something to copy.
        # Asked once, in the search popup, beside the results - NOT
        # before the search, which runs without it. A device signed with
        # the wrong key answers by naming itself and refusing to list
        # its doors, so the search is worth making without one and the
        # answers are not yet worth picking.
        needed_to_probe=True,
        # The button beside the box. The key is a string sitting in a
        # Meross account and the only way to see it is to log in, so
        # "go and run a command" was the answer right up until somebody
        # was standing at this form without a terminal.
        fetch=FieldFetch(
            action=ACCOUNT_KEY_FETCH,
            # Two words. The detail is a tooltip: a button wide enough
            # to explain itself crowds out everything beside it, and
            # these sit in a row under a text box.
            label="Fetch key",
            title="Sign in to your Meross account once to read the key",
            inputs=(
                Field(name="email", label="Meross account email"),
                Field(
                    name="password",
                    label="Meross account password",
                    kind=SECRET,
                    # On hover, where a sentence belongs. Somebody being
                    # asked for an account password by a box on their
                    # wifi is owed this - but owed it once, not as a
                    # paragraph that lives there forever.
                    help="Used once to sign in and read the key. Not "
                    "saved, not logged, and never sent anywhere but "
                    "Meross.",
                ),
            ),
        ),
        help="Shared by every device on your Meross account. Fetch it "
        "with the button, or run: python -m garagebridge fetch-key",
    ),
    Field(
        name="device_uuid",
        # No placeholder. It carried the first ten characters of one real
        # device's uuid for a while, which is not an example of anything -
        # a uuid has no shape worth showing beyond "32 hex characters",
        # and ghost text that looks copyable invites copying.
        label="Device uuid",
        # Established by the search, not typed. See Field.discovered.
        discovered=True,
        help="Printed by the same fetch-key command, beside the device's "
        "name. The bridge also reads the device's MAC out of it, so there "
        "is nothing else to look up.",
    ),
    Field(
        name="channel",
        label="Door channel",
        # Established by the search, not typed. See Field.discovered.
        discovered=True,
        kind=INTEGER,
        # ZERO, verified against a real MSG100 on firmware 7.1.1. The old
        # default of 1 made every read fail in a way that read like a
        # protocol fault rather than an off-by-one.
        #
        # This default stays while the travel times lose theirs, and the
        # distinction is the whole rule: the driver knows its own product.
        # It has no idea how long your door takes.
        default=0,
        required=False,
        help="0 on an MSG100 - confirmed on firmware 7.1.1. Change it "
        "only if reading the door's state fails and names this setting.",
    ),
    Field(
        name="module_window_seconds",
        label="Meross door duration (seconds)",
        kind=NUMBER,
        # EMPTY, not the factory setting.
        #
        # Nothing can read this off the module, so a default here is a
        # guess wearing the same clothes as an entered value, and it is
        # acted on: it greys the button. 15 sat here for a day and
        # greyed an owner's button for fifteen seconds after every stop
        # over a module set to 5. Left blank, the bridge withholds
        # nothing until somebody tells it the number.
        default=0,
        required=False,
        help="Copy the 'door open/close duration' from the Meross app. "
        "The module ignores a command sent while it is still acting on "
        "the last one, which is why a door stopped part way will not "
        "reverse immediately; this is how long that lasts. Left blank, "
        "the press is sent anyway and may be silently dropped - which "
        "is the behaviour without this field at all.",
    ),
    # device_mac was a field here and is gone. A Meross uuid ends with the
    # device's MAC, colons removed, so asking for it was asking somebody
    # to go and look up something the uuid already carries. See
    # mac_from_uuid.
    #
    # It also meant the one feature that survives a DHCP move was opt-in,
    # behind a question most people cannot answer, so most would skip it.
)


def mac_from_uuid(device_uuid: str) -> str:
    """The device's MAC, which its uuid already contains.

    Meross uuids are a prefix followed by the MAC with the colons taken
    out. No example here: the only one available is a real device's
    identity, and that device is not the one being added.

    The evidence is thin - one unit - so this is written to fail
    harmlessly rather than to be trusted. If a uuid does not end in
    twelve hex characters, or does and they are not really the MAC, the
    consequence is that the neighbour-table lookup finds nothing and the
    configured address stands: exactly how a door with no MAC behaved
    before. A wrong MAC cannot address some other device either, because
    a MAC that is not on the network matches no row at all.
    """
    tail = device_uuid.strip()[-12:].lower()
    if len(tail) != 12 or any(c not in "0123456789abcdef" for c in tail):
        return ""
    return ":".join(tail[index:index + 2] for index in range(0, 12, 2))


class MerossDoorDriver(DeviceDriver):
    """Builds a garage door driven by an MSG100 on the local network.

    Takes the clock and a parent logger at construction - things the owner
    is never asked about and must not be able to configure - so that
    `build` deals only in what was declared.
    """

    def __init__(self, clock: Clock, logger: logging.Logger | None = None) -> None:
        self._clock = clock
        self._log = logger or logging.getLogger(__name__)

    @property
    def model_key(self) -> str:
        return "meross.msg100"

    @property
    def family(self) -> str:
        return GarageDoor.KIND

    @property
    def family_label(self) -> str:
        return GarageDoor.LABEL

    @property
    def manufacturer(self) -> str:
        return "Meross"

    @property
    def model(self) -> str:
        return "MSG100"

    @property
    def fields(self) -> FieldSet:
        return MSG100_FIELDS

    @property
    def probeable(self) -> bool:
        """It can be searched for: these answer on the LAN, and they say
        who they are even to a request signed with the wrong key."""
        return True

    @property
    def nothing_found_hint(self) -> str:
        """The same sentence a device that stops answering gets, from the
        same constant: this protocol is LAN-only, so two machines on two
        networks is the commonest reason for silence."""
        return SAME_NETWORK

    async def probe(self, values: dict) -> list[Found]:
        """Every Meross door this bridge can see on its own network.

        A device answers a properly-formed envelope even when the key is
        wrong - with method ERROR, and its uuid in the header. So the
        search needs no credential: find first, key afterwards. An
        unsigned request gets the connection dropped, which is why this
        signs with whatever it has, including nothing.

        **One entry per DOOR, not per device.** An MSG200 drives three,
        and they are three separate things to add. Without a working key
        the channels cannot be read, so the device appears once,
        unconfirmed, saying what it is not yet able to say.

        Addresses come from the neighbour table after a sweep of the /24,
        so this asks the handful of things that are actually on the
        network rather than all 254 addresses.
        """
        key = str(values.get("device_key", "") or "").strip()

        # One address when the caller already has one. Each found device
        # carries its OWN account key - two openers in a house can be on
        # two accounts - so a key arrives attached to a single device and
        # re-asking the whole subnet with it would be both slow and
        # wrong, signing every other device's door with a credential
        # that belongs to one of them.
        known = str(values.get("host", "") or "").strip()
        hosts = [known] if known else await self._on_the_network()
        if not hosts:
            self._log.info("probe found nothing on the network to ask")
            return []

        envelope = MerossEnvelope(key=key or UNSIGNABLE)
        async with httpx.AsyncClient(
            # Tighter than the device client. This runs while somebody
            # waits at a form, against addresses that are mostly not
            # Meross devices and will never answer.
            timeout=httpx.Timeout(connect=1.0, read=2.5, write=2.5, pool=1.0)
        ) as client:
            answers = await asyncio.gather(
                *(self._ask(client, envelope, host, bool(key)) for host in hosts),
                return_exceptions=True,
            )

        found: list[Found] = []
        for answer in answers:
            if isinstance(answer, BaseException):
                continue
            found.extend(answer)
        return found

    async def fetch(self, action: str, values: dict) -> dict:
        """Read the account key out of Meross's cloud, once.

        The same login the fetch-key command makes - one implementation,
        so the button and the terminal cannot drift apart. The email and
        password go to Meross and nowhere else: not to disk, not to the
        journal, and not into the error if it fails.

        The region is not asked for. Meross runs three clouds, an
        account lives on exactly one of them, and which one is not
        something people know about their own account - so all three are
        tried. See account_details.
        """
        if action != ACCOUNT_KEY_FETCH:
            raise UnknownFetch(action)

        from .keyfetch import KeyFetchError, account_details

        try:
            key, devices = await account_details(
                str(values.get("email", "")).strip(),
                str(values.get("password", "")),
            )
        except KeyFetchError as problem:
            raise FetchFailed(str(problem)) from None

        # The device list is read in the same breath and deliberately
        # dropped: the uuid a device needs comes from asking the device
        # itself, on the LAN, where it can also say which doors it
        # drives. A cloud list would be a second source for the same
        # fact, free to disagree.
        self._log.info(
            "fetched the account key (%d device(s) on the account)", len(devices)
        )
        return {"device_key": key}

    def identity_of(self, values: dict) -> str:
        """A door, not a device: one opener can drive several.

        Two doors on one MSG200 share a uuid and differ only by channel,
        so the uuid alone would mark the second one as already connected
        the moment the first was added - and hide it from the list
        somebody was using to add it.
        """
        uuid = str(values.get("device_uuid", "") or "").strip()
        if not uuid:
            return ""
        return f"{uuid}#{int(values.get('channel', 0) or 0)}"

    async def _on_the_network(self) -> list[str]:
        """The addresses worth asking: whatever is in the neighbour table.

        Swept first, because a device nobody has spoken to recently is
        not in the table yet. The sweep sends empty datagrams and waits a
        moment; it is the same mechanism a door uses to re-find itself
        after a DHCP move.
        """
        here = detect_lan_address()
        if here is None:
            self._log.warning("cannot tell which network this bridge is on")
            return []
        await provoke_arp(here)
        return [address for address, _mac in NeighbourTable().entries()]

    async def _ask(
        self,
        client: httpx.AsyncClient,
        envelope: MerossEnvelope,
        host: str,
        signed: bool,
    ) -> list[Found]:
        """One address. Anything that is not a Meross device says nothing."""
        message = envelope.build(NAMESPACE_SYSTEM_ALL, "GET", {})
        try:
            response = await client.post(f"http://{host}/config", json=message)
            answer = response.json()
            header = answer["header"]
            uuid = str(header["uuid"])
        except Exception:
            # Everything on a home network is in this list - printers,
            # phones, a television. Not answering, or answering with
            # something that is not a Meross envelope, is the ordinary
            # case and not worth a line in the log.
            return []

        if header.get("method") != "GETACK":
            # It is a Meross device and it told us who it is, but it did
            # not accept the key - so the channels are unreadable and we
            # cannot say it is even a door. Reported anyway: somebody
            # looking for a door that is missing needs to see that
            # something is there.
            return [
                Found(
                    identity=uuid,
                    # The address, and nothing else. A row in a list is
                    # read at a glance; what it is NOT yet able to say
                    # is carried by its tag and its tooltip.
                    label=host,
                    detail=f"uuid {uuid}",
                    values={"host": host, "device_uuid": uuid},
                    confirmed=False,
                )
            ]
        return self._doors_on(answer, host, uuid)

    def _doors_on(self, answer: dict, host: str, uuid: str) -> list[Found]:
        """The garage doors a System.All answer declares, one Found each."""
        try:
            digest = answer["payload"]["all"]["digest"]
            channels = [int(entry["channel"]) for entry in digest["garageDoor"]]
        except (KeyError, TypeError, ValueError):
            # It answered and the key was right, so it is a Meross device
            # on this account - just not a garage opener.
            return []

        try:
            firmware = answer["payload"]["all"]["system"]["firmware"]["version"]
            described = f", firmware {firmware}"
        except (KeyError, TypeError):
            described = ""

        several = len(channels) > 1
        return [
            Found(
                identity=f"{uuid}#{channel}",
                # The address, plus which door when one opener drives
                # several - the only thing that tells two rows apart.
                label=host + (f"  door {index + 1}" if several else ""),
                detail=f"uuid {uuid}, channel {channel}{described}",
                values={"host": host, "device_uuid": uuid, "channel": channel},
            )
            for index, channel in enumerate(channels)
        ]

    def build(self, spec: DeviceSpec) -> IoTDevice:
        values = spec.values
        return DoorController(
            device=MerossLanDoorDevice(
                address=self._address(spec),
                device_key=values["device_key"],
                device_uuid=values["device_uuid"],
                channel=int(values.get("channel", 0)),
                logger=self._log.getChild("meross"),
            ),
            clock=self._clock,
            identifier=spec.identifier,
            name=spec.name,
            open_seconds=float(values.get("open_seconds", 12.0)),
            close_seconds=float(values.get("close_seconds", 11.0)),
            module_window_seconds=float(
                values.get("module_window_seconds", DEFAULT_MODULE_WINDOW_SECONDS)
            ),
            close_grace_seconds=float(
                values.get("close_grace_seconds", DEFAULT_CLOSE_GRACE_SECONDS)
            ),
            # One logger per door, so a two-door journal says which one
            # moved without every line repeating it.
            logger=self._log.getChild(f"door.{spec.identifier}"),
        )

    def _address(self, spec: DeviceSpec):
        """Pinned, and re-found when the address stops answering.

        The MAC comes out of the uuid rather than from the owner, so
        following the device through a changed DHCP lease is what happens
        by default instead of a box somebody could not fill in. A uuid
        that does not yield one leaves the host pinned, which is the
        behaviour a blank MAC always had.
        """
        host = spec.values["host"]
        mac = mac_from_uuid(str(spec.values.get("device_uuid", "")))
        if mac:
            self._log.info(
                "door %s uses the Meross at %s, tracking %s",
                spec.identifier,
                host,
                mac,
            )
            return MacTrackedHost(
                host=host,
                mac=mac,
                logger=self._log.getChild("discovery"),
            )
        self._log.info("door %s uses the Meross at %s", spec.identifier, host)
        return FixedHost(host)
