"""Everything this bridge answers for, by id.

Replaces a hard-coded dictionary with one key in it. That dictionary was
honest about being temporary - it said a second device would be "added
here and every consumer learns about it at once" - and this is that,
except the entries now come from configuration rather than from a literal.

**It holds IoTDevice, not DoorController.** Nothing in here knows what a
door is, which is the whole point: when a lock arrives it is added to the
same catalogue and /api/devices lists it without a line changing. The
door-shaped routes ask for a door specifically, and get told no if the id
names something else - see `door`.
"""

from __future__ import annotations

import logging

from .iot import IoTDevice

LOGGER = logging.getLogger(__name__)


class UnknownDevice(Exception):
    """No device answers to that id."""


class DuplicateDevice(Exception):
    """Something in here already answers to that id."""


class WrongFamily(Exception):
    """That id exists, but is not the kind of thing being asked for.

    Distinct from UnknownDevice on purpose. "There is no device called
    `front`" and "`front` is a lock, and you asked it to open like a
    door" are different mistakes, and a caller can act on the second.
    """


class Catalogue:
    """The devices, in the order configured.

    Order is the one thing the catalogue decides; a device owns
    everything else about itself. Insertion order is kept because it is
    the owner's own stated preference - the order they listed their doors
    is the order a screen should offer them - and nothing here is entitled
    to re-sort that into alphabetical or anything else.
    """

    def __init__(self, devices: list[IoTDevice]) -> None:
        self._devices = list(devices)
        self._by_id = {device.identifier: device for device in self._devices}

    def add(self, device: IoTDevice) -> None:
        """Start answering for a device, now, without a restart.

        The owner adds a door on the admin page and it is there - no
        `sudo nano`, no `systemctl restart`, no window where the garage is
        unanswerable because a config file was being edited. That is the
        whole reason this list stopped being immutable.

        Appended rather than sorted: the order devices were added is the
        order they are offered, and a new door belongs at the end rather
        than wherever its name falls in an alphabet.
        """
        if device.identifier in self._by_id:
            # The declared-device store refuses this first, so reaching
            # here means two sources of devices disagree. Refusing is the
            # only safe answer: the alternative is one of two doors
            # silently shadowing the other on every route.
            raise DuplicateDevice(device.identifier)
        self._devices.append(device)
        self._by_id[device.identifier] = device

    async def remove(self, identifier: str) -> IoTDevice:
        """Stop answering for it, and let go of whatever it held.

        Released here rather than by the caller, because the catalogue is
        what knew the device existed. A removed door's socket is closed
        the moment it stops being listed, instead of surviving until the
        process ends.

        A press already in flight keeps its own reference and finishes -
        the route holds the object, not the id. It may fail on a closed
        socket and answer 503, which is the honest outcome of removing a
        door somebody was pressing at that instant.
        """
        device = self.find(identifier)
        self._devices = [d for d in self._devices if d.identifier != identifier]
        del self._by_id[identifier]
        await device.aclose()
        return device

    def __len__(self) -> int:
        return len(self._devices)

    @property
    def devices(self) -> list[IoTDevice]:
        return list(self._devices)

    def find(self, identifier: str) -> IoTDevice:
        """The device with that id, or UnknownDevice."""
        try:
            return self._by_id[identifier]
        except KeyError:
            raise UnknownDevice(identifier) from None

    def of_kind(self, identifier: str, kind: str) -> IoTDevice:
        """The device with that id, if it is the kind asked for.

        The door routes call this. It is what lets a door-shaped verb
        refuse a camera without the route inspecting any types itself -
        the device already said what it is, and this only compares two
        strings.
        """
        device = self.find(identifier)
        if device.kind != kind:
            raise WrongFamily(
                f"{identifier!r} is a {device.kind}, not a {kind}"
            )
        return device

    async def describe(self) -> list[dict]:
        """What every device says about itself, in order.

        Collected, not composed. This used to lay identity over each
        device's answer, which put the catalogue in the business of
        deciding how a device presents itself. A device describes itself
        completely now - see IoTDevice.describe - and the only thing left
        here is the order, which is the one thing a collection owns.

        Over a snapshot, because describing a device awaits a reading from
        it and the list can now change while that is happening - somebody
        adding a door on the admin page as a car reads the listing.
        """
        return [await device.describe() for device in self.devices]

    async def aclose(self) -> None:
        """Release every device, whatever each of them turns out to be.

        The service used to walk its own list of doors on the way out,
        which meant shutdown was the one place still written in terms of
        doors - add a lock and it would have been left holding its socket
        until somebody remembered this loop. Everything in here is an
        IoTDevice and every IoTDevice can be closed, so there is nothing
        left to remember.

        Each is attempted even if an earlier one fails. A device that
        cannot be let go of must not strand the ones after it, and the
        process is ending regardless.
        """
        for device in self._devices:
            try:
                await device.aclose()
            except Exception:
                LOGGER.exception("could not release %s", device.identifier)
