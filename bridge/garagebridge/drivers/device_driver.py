"""What it takes to turn a filled-in form into a working device.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

import abc
from dataclasses import field
from .found import Found
from .unknown_fetch import UnknownFetch
from ..declared import DeviceSpec
from ..fields import FieldSet
from ..iot import IoTDevice


class DeviceDriver(abc.ABC):
    """One product this bridge knows how to drive."""

    @property
    @abc.abstractmethod
    def model_key(self) -> str:
        """Stable identifier, saved against every device it builds.

        Appears in the declared-device file, so it must survive a rename
        of the class and a change to the display name. Namespaced by
        convention - "meross.msg100" - because the model number alone
        belongs to whoever made it and two makers will eventually collide.
        """

    @property
    @abc.abstractmethod
    def family(self) -> str:
        """Which kind of thing this drives - the `kind` its devices report.

        The same string a built device answers with, so a catalogue
        lookup for a door and a dropdown entry for a door cannot disagree.
        """

    @property
    @abc.abstractmethod
    def family_label(self) -> str:
        """What a person calls that kind. "Garage Door", not "door"."""

    @property
    @abc.abstractmethod
    def manufacturer(self) -> str:
        """Who made it, as a person would say it. Grouping only.

        It decides nothing. It exists because "Meross MSG100" is how
        somebody standing in a garage with the box in their hand knows
        which entry is theirs.
        """

    @property
    @abc.abstractmethod
    def model(self) -> str:
        """The product name, as printed on the thing. "MSG100"."""

    @property
    @abc.abstractmethod
    def fields(self) -> FieldSet:
        """Everything a device of this model must be told, whole chain."""

    @property
    def probeable(self) -> bool:
        """Whether this model can be searched for at all.

        False by default, and the default is the honest one: most things
        cannot be found by looking. A driver that can search says so, and
        a driver that cannot gets a page that stops offering a Find
        button it would be unable to answer - rather than one that
        offers it, searches, finds nothing, and leaves somebody deciding
        whether their device is broken.

        "Found nothing" and "cannot look" are different answers and must
        not be shown as the same one.
        """
        return False

    @property
    def probe_advice(self) -> str:
        """What to tell somebody when there is nothing to search with.

        Shown in place of the search, so it has to say where the answers
        actually come from. The default sends them to whoever made the
        thing, which is the only general answer; a driver whose values
        come from somewhere else - or that has no hardware at all -
        overrides it.
        """
        return (
            f"This bridge cannot search for a {self.manufacturer} "
            f"{self.model}. Its settings have to come from the "
            "manufacturer's own app or documentation."
        )

    @property
    def nothing_found_hint(self) -> str:
        """The one thing worth saying when a search comes back empty.

        A driver's to give, because why a search finds nothing depends
        on how it looks: a LAN protocol fails when the two machines are
        on different networks, a cloud one when an account is wrong.

        Shown only in that case - it is the answer to something that
        just happened, not a line parked above the form. Empty is a
        perfectly good value.
        """
        return ""

    async def probe(self, values: dict) -> list[Found]:
        """Everything of this model the bridge can see, right now.

        What fills the Add dialog. Called before any device exists, which
        is why it is on the DRIVER and not on IoTDevice - there is nothing
        to ask yet. (IoTDevice.probe is the other question entirely: an
        existing device asking whether its own hardware is still there.)

        `values` is whatever the owner has typed so far, which may be
        nothing. A driver that can find more with a credential in hand
        should use it and say more; one that finds nothing without it
        should return an empty list rather than an error.

        The default is empty: a driver that cannot look is not broken,
        and a simulator has nothing to look for. The page shows "none
        found", which is the truth.

        Never raises. A network that will not answer is an empty list and
        a quiet log - this runs while somebody is waiting at a form.
        """
        return []

    async def fetch(self, action: str, values: dict) -> dict:
        """Go and GET a value the owner would otherwise have to find.

        Declared by a field (see FieldFetch) and run here. Returns the
        values to fill in - a dict, not a single string, because one
        login can reasonably yield several answers.

        `values` carries whatever the fetch's own inputs collected. They
        are a means to an end: a cloud password is not a device setting,
        and nothing here stores, logs or returns one.

        Never called unless a field declared it, so the default is an
        error rather than a shrug - reaching it means a page asked for a
        fetch this driver never offered.
        """
        raise UnknownFetch(action)

    @property
    def editable(self) -> tuple:
        """The fields a device can be asked to change its mind about.

        Everything that is neither established by a search nor a secret:
        what it is called, how long it takes to move. Those are the
        things an owner revises - a door gets slower, a name turns out
        to be ambiguous once there are two of them.

        What is left out is left out for a reason. An address or a
        serial is what the device SAID, and hand-editing it would be
        inventing hardware; a secret is write-only, so offering it for
        editing would mean showing it first.

        Derived rather than declared, so a driver that adds a field gets
        the right answer without being asked a second question about it.
        """
        return tuple(
            field for field in self.fields.fields
            if not field.discovered and not field.secret
        )

    def identity_of(self, values: dict) -> str:
        """What makes a saved device THAT unit rather than another.

        The framework matches this against what a probe found, to mark
        the ones already connected. Returning "" means "cannot tell",
        and nothing is ever marked - which is the safe way round: a
        wrongly matched device would be hidden from a list somebody is
        using to find it.
        """
        return ""

    @abc.abstractmethod
    def build(self, spec: DeviceSpec) -> IoTDevice:
        """The live device, from values its own fields already accepted.

        Dependencies that are not the owner's business - a clock, a
        logger, an http client - belong to the driver and are given to it
        when it is constructed. This takes nothing but what was declared.
        """

    def as_json(self) -> dict:
        """What the page needs to offer this model and then ask for it."""
        return {
            "model": self.model_key,
            "family": self.family,
            "familyLabel": self.family_label,
            "manufacturer": self.manufacturer,
            "modelLabel": self.model,
            "fields": self.fields.as_json(),
        }
