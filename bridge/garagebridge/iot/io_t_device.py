"""Anything the bridge answers for - a door, a lock, a camera.

Its family, and why it is shaped this way, is in garagebridge.iot.
"""

from __future__ import annotations

import abc
from .probe_result import ProbeResult


class IoTDevice(abc.ABC):
    """One controllable thing, as the bridge's own catalogue sees it."""

    @property
    @abc.abstractmethod
    def identifier(self) -> str:
        """Stable, and the key everything else references.

        Appears in routes, in the activity log, and in whatever the client
        stores against it - so it must survive a rename. The owner calling
        a door "Left bay" instead of "Garage" is a change of [name], never
        of this.
        """

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """What to call it when something has to be said about it.

        For people, not for addressing - "Left bay", not a host name. A
        message naming an IP tells a driver nothing they can act on and
        publishes the layout of a home network onto a screen in a car park.
        """

    @property
    @abc.abstractmethod
    def kind(self) -> str:
        """Which family this belongs to - "door", "lock", "camera".

        Consumed by clients choosing a glyph and by the API choosing which
        verbs are even offered. It is NOT a type check in disguise: nothing
        in the bridge branches on this to decide behaviour, because the
        object already knows its own.
        """

    @property
    @abc.abstractmethod
    def group_label(self) -> str:
        """What a LIST of these is called - "Garage doors", "Cameras".

        A device says where it belongs rather than a screen deciding, so
        a bridge holding doors and a lock groups them without anything
        on the far end learning the word "door". The family answers this
        for all of its implementations, the same way it answers [kind],
        so two drivers for the same family cannot head their devices
        differently.

        Plural on purpose: this is a heading over a group, not a name for
        a single device. What one of them is called belongs to the thing
        that offers them for adding - see DeviceDriver.family_label.
        """

    def identify(self) -> dict:
        """Who this is, in the terms every device shares.

        One place builds this, so a device cannot be named one thing in a
        listing and something else in a log. Both ask here.
        """
        return {
            "id": self.identifier,
            "name": self.name,
            "kind": self.kind,
            "groupLabel": self.group_label,
        }

    async def describe(self) -> dict:
        """Everything this device has to say about itself, complete.

        Concrete on purpose. A caller gets a whole description or nothing
        and never has to assemble one. Identity is applied LAST, so a
        family that reported an id of its own cannot contradict the id it
        is catalogued under - the contradiction is not corrected, it is
        unexpressible.
        """
        return {**await self.report(), **self.identify()}

    async def aclose(self) -> None:
        """Let go of whatever this device was holding. Nothing, by default.

        Here rather than on a family because shutting down is the one
        thing every kind of device has in common and no kind has an
        opinion about: the catalogue closes everything it holds without
        asking what any of it is. A device with a socket open overrides
        this; most do not, and inherit the honest no-op.
        """

    @abc.abstractmethod
    async def probe(self) -> ProbeResult:
        """Go and see whether the hardware is there. Now, on this LAN.

        Abstract because every device has something to answer this with,
        and the ones that do not - a simulation - have the shortest
        answer of all rather than no answer. A device that cannot say
        whether it is connected to anything is a device nobody can
        diagnose without reading the journal.

        **Not the same question as `report`.** A report says what the
        device IS - the door is closed, the lock is engaged - and a door
        that cannot be reached still reports, saying so. This asks
        whether there is anything on the other end at all, which is the
        question somebody has while typing an address into a form, and
        the one the answer to a failed press hinges on.

        It may be asked of a device that was configured moments ago and
        has never worked. It must not raise: being unreachable is the
        answer, not an error.

        It is also entitled to ignore any backoff its implementation
        keeps. Somebody asking this is asking for a fresh attempt, not
        for what was true a minute ago.
        """

    @abc.abstractmethod
    async def report(self) -> dict:
        """This device's own current state, in its own vocabulary.

        A door reports a position and what a press would do next; a camera
        would report whether it is streaming. Nothing here says which, and
        nothing reading a catalogue should assume - it is passed through to
        whoever asked.

        Identity is not repeated here. describe() adds it.
        """
