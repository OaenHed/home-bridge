"""Something this bridge controls, in the only terms every one of them shares.

NOT to be confused with DoorDevice in device.py. That is the HARDWARE seam -
what the bridge needs from one particular MSG100 on the end of a wire, and it
answers "which opener". This answers "which thing", and a door, a lock and a
camera are all one of these while only a door is a DoorDevice.

**Deliberately almost empty**, for the same reason as IoTController on the
client, whose own note puts it best: a universal interface with act() and
read() on it is always secretly shaped like whichever device was written
first - which here would mean every future device pretending to be a garage
door. What is genuinely common between a door, a lock and a doorbell is that
you can identify it, name it, say what kind of thing it is, and ask it to
describe itself.

The VERBS belong to each family. A door offers a press and a reading; a
camera offers a stream; neither has any business appearing in the other's
vocabulary. The API routes are family-shaped for exactly that reason -
/api/door/{id}/press is a door's verb, and a camera would get its own path
rather than a press it would have to refuse.

If this class ever grows a method only one family uses, that is the signal it
has started being shaped like that family.

**Why describe() is here and not on the family.** Listing what a bridge
controls has to work without the lister knowing what anything IS. The
alternative is a ladder of isinstance checks in the API deciding how to
render each kind, which goes stale the first time somebody adds a device and
forgets the ladder. Each device answers for itself; the CONTENT of that
answer is entirely the family's business and nothing here constrains it.

**A description is assembled by the device and by nobody else.** describe()
is concrete, and it is the only thing that ever builds one: identity from
identify(), state from the family's report(), joined inside the object. The
catalogue used to lay identity over each device's answer on the way out,
which meant two things were writing one dict and only one of them was the
device. Nothing outside composes a description now, so nothing outside can
compose a different one.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass

from .fields import Field, FieldSet


@dataclass(frozen=True)
class ProbeResult:
    """Whether the thing a device drives is actually there, asked just now.

    Two parts, and both are needed. `reachable` is what a screen draws.
    `detail` is what somebody fixes the problem with - the address that
    did not answer, the channel that is not on the device, the fact that
    there was nothing to look for because it is a simulation. A bare
    false tells you to go and read a log, which is where this question
    gets asked instead of.

    Deliberately not a door's answer, a lock's answer or a camera's. It
    says nothing about what the device IS or what state it is in - only
    whether the bridge can currently talk to whatever it is wired to.
    """

    reachable: bool
    detail: str = ""

    def as_json(self) -> dict:
        return {"reachable": self.reachable, "detail": self.detail}

# The top of the field chain: what has to be known about ANY device,
# whatever it turns out to be. Exactly one thing - what to call it. Its id
# is not here because nobody is asked for one; it is derived from the name
# and then fixed, because an id appears in routes and logs and must survive
# a rename. See DeclaredDevices.identifier_for.
#
# Every family extends this (see GarageDoor.FIELDS), so a new family gets
# the name question without restating it, and a change here reaches all of
# them at once.
IDENTITY_FIELDS = FieldSet(
    (
        Field(
            name="name",
            label="Name",
            # The example, in ghost text. A door called "Left bay" is more
            # use on a screen with two doors than "Garage" twice.
            placeholder="Left bay",
        ),
    )
)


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
