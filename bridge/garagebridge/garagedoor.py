"""What every garage door offers, whatever is on the other end of the wire.

The middle rung of three, and the one that says what a door IS:

    IoTDevice       anything the bridge answers for - a door, a lock, a
                    camera. Identity and a self-description, nothing more.
    GarageDoor      this. The vocabulary of one FAMILY: a press, and a
                    reading. The only verbs the door routes know.
    DoorDevice      one particular piece of hardware on the end of a wire
                    (see device.py). The Meross MSG100 is the only one
                    that exists; the simulator is the other.

**Why a family interface at all, when there is one door.** Because the
routes were talking to DoorController - the inference engine - and so
every future opener had to BE that class to be reachable. The thing a
client needs from a door is four lines long and has nothing to do with
how position is worked out: press it, read it, and know what to call it.
That is what this is, and DoorController is now one implementation of it
rather than the definition of it.

The next opener is the test of whether this was worth doing. A ratgdo or
a Tailwind reports its position outright, with real open and close
commands and no travel timer at all; it implements this directly and
shares none of DoorController's dead reckoning. Nothing in api.py changes
when it arrives.

**Why the verbs live here and not on IoTDevice.** A universal act()/read()
pair is always secretly shaped like whichever device was written first -
which here would mean every future device pretending to be a garage door.
See IoTDevice's own note. A press belongs to doors, a stream belongs to
cameras, and the routes are family-shaped for the same reason: a camera
gets its own path rather than a press it would have to refuse.

**What is deliberately NOT here.** `status` (what was last known, without
touching the wire) and `confirm_seconds` are DoorController's own, not the
family's. Nothing outside the implementation reads either, and putting
them here would oblige a cloud-backed door to invent a cached reading it
does not have. The interface holds what callers actually use.
"""

from __future__ import annotations

import abc
import enum
from dataclasses import dataclass

from .doorstate import DoorStatus, Interruption, NextAction
from .fields import NUMBER, Field
from .iot import IDENTITY_FIELDS, IoTDevice

# What every garage door needs told, whatever is on the end of the wire.
#
# The middle of the field chain: identity above, the product's own
# credentials below. These three are here rather than in a driver because
# they are facts about a DOOR - how long the thing takes to move - and the
# next opener brand must not have to redeclare them, nor be able to
# disagree about what they are called.
#
# **The travel times have no defaults, deliberately.** They were 12.0 and
# 11.0 for a while, which are one particular door in one particular
# garage, measured with a stopwatch - presented to everybody else as
# though the bridge knew. It cannot know. Nothing in here has ever seen
# the door, and a wrong open time is not harmless: it decides whether the
# next press stops the door or closes it, so a guess that reads high
# turns a press meant to stop a moving door into one that shuts it.
#
# An empty box asks a question. A box holding 12 answers it, wrongly, and
# looks like it was checked.
DOOR_FIELDS = IDENTITY_FIELDS.extend(
    Field(
        name="open_seconds",
        label="Seconds to open",
        kind=NUMBER,
        # No placeholder either. "12.5" was one door in one garage,
        # and ghost text that looks like an answer gets copied.
        help="Time a full open with a stopwatch, and set this slightly "
        "SHORT of it. Short means a press stops a door still moving; long "
        "means a press meant to stop it closes it instead. Do not take it "
        "from the opener's app - those only offer multiples of five.",
    ),
    Field(
        name="close_seconds",
        label="Seconds to close",
        kind=NUMBER,
        help="Time a full close. Only decides when a close is overdue - "
        "the door's own sensor reports the real arrival - so it does not "
        "need to be exact.",
    ),
    # close_grace_seconds is NOT asked for. It is how long this bridge
    # waits past the expected arrival before saying a close did not
    # land - its own tolerance, not a fact about anybody's door - and
    # nobody filling in this form has a basis for choosing a different
    # number. DoorController holds the one value; see its signature.
)


class PressResult(enum.Enum):
    """How a press ended. Five answers, and none interchangeable."""

    PRESSED = "pressed"
    OFFLINE = "offline"
    # The press declared an intent the door disagreed with. Nothing was
    # pulsed. Pressing again goes through - see Interruption.
    INTERRUPTED = "interrupted"
    # A press that arrived during the hold an interruption opened. Nothing
    # was pulsed and nothing was queued.
    #
    # This is a SEPARATE result from INTERRUPTED because it answers a
    # different question. Interrupted means "the door is not what you
    # think". Held means "you have already been told that, and the pause
    # is not over". A client that cannot tell them apart cannot say
    # anything useful about either.
    HELD = "held"
    # The door is already travelling and this hardware cannot interrupt
    # it. Nothing was sent, and nothing would have arrived if it had
    # been - an MSG100 takes a position and a moving door has none left
    # to give it. See garagebridge.presses.
    #
    # Separate from HELD, which is a PAUSE and ends. This is not a
    # pause: there is nothing to wait for except the door arriving, and
    # the reason a client shows is different in kind - "it is closing"
    # rather than "wait a moment".
    UNREACHABLE_WHILE_MOVING = "moving"


@dataclass(frozen=True)
class PressOutcome:
    """Everything that happened, and the door it left behind.

    One value, built complete, carrying the status with it - so a caller
    never has to read the door again to find out what its own press did,
    and the result and the state it is describing cannot be a request
    apart.

    Family vocabulary rather than one implementation's: this is the shape
    of the answer, and the HTTP code it maps to, for any garage door.
    """

    result: PressResult
    status: DoorStatus
    interruption: Interruption | None = None
    # Seconds left on the hold, for a HELD outcome. The client shows this
    # rather than counting down a copy of its own - the hold is the
    # bridge's rule, so the bridge is the only thing entitled to say when
    # it ends.
    seconds_remaining: float = 0.0

    @property
    def http_status(self) -> int:
        if self.result is PressResult.OFFLINE:
            return 503
        if self.result is PressResult.INTERRUPTED:
            # Not an error: the request was understood and deliberately not
            # performed. 409 says the state conflicts with the premise.
            return 409
        if self.result is PressResult.UNREACHABLE_WHILE_MOVING:
            # 409 like an interruption: understood, and deliberately not
            # performed because the door's state is incompatible with
            # it. Not 429 - waiting changes nothing except that the door
            # arrives.
            return 409
        if self.result is PressResult.HELD:
            # 429 rather than another 409: the premise has not changed
            # since the 409 that preceded it, only the clock has. "Too
            # many requests" is exactly what this is, and Retry-After is
            # the standard way to say how long - see seconds_remaining.
            return 429
        return 202

    def as_json(self) -> dict:
        body = {"result": self.result.value, "door": self.status.as_json()}
        if self.interruption is not None:
            body["interrupt"] = self.interruption.as_json()
        if self.result is PressResult.HELD:
            body["secondsRemaining"] = round(self.seconds_remaining, 2)
        return body


class GarageDoor(IoTDevice):
    """A door that can be pressed and read. Both, or it is not one."""

    # The family's name for itself, in one place. Routes ask the catalogue
    # for this rather than spelling "door" at each call site, so the string
    # a device answers with and the string a route looks for cannot drift.
    KIND = "door"

    # And its names for people. Here rather than in each driver, which is
    # where they used to be: two drivers both spelling "Garage Door" is
    # two answers to one question, and the day one of them is corrected
    # the dialog lists the same family twice.
    LABEL = "Garage Door"          # one of them, in a list of things to add
    GROUP_LABEL = "Garage doors"   # a heading over several of them

    @property
    def kind(self) -> str:
        """Fixed by the family, not offered to implementations.

        Concrete on purpose. A GarageDoor claiming to be a camera would be
        catalogued as one, routed as one, and drawn with the wrong glyph on
        every screen - so the subclass is not given the chance. What it is
        free to choose is its id and its name.
        """
        return self.KIND

    @property
    def group_label(self) -> str:
        """Also the family's, and for the same reason as [kind]."""
        return self.GROUP_LABEL

    @abc.abstractmethod
    async def refresh(self) -> DoorStatus:
        """Go and look, then say what the door is.

        Reads the hardware rather than answering from memory, because
        every decision in this bridge is made on a reading taken at the
        top of the request that needs it. An implementation that cannot
        reach its door returns a status saying so - being unreachable is
        an answer about the door, not an exception.
        """

    @abc.abstractmethod
    async def press(
        self,
        intent: NextAction | None = None,
        hold_seconds: float = 0.0,
        open_guard_seconds: float = 0.0,
    ) -> PressOutcome:
        """One press of the button, with the two pauses the caller sets.

        The signature IS the client contract, which is why it is pinned
        here rather than left to whichever class happens to implement a
        door. DoorController's own docstring is the long version of what
        each argument means and why the caller owns the numbers; in short:

        `intent` is what the press is FOR, checked against what the next
        press will actually do. A disagreement withholds the pulse and
        comes back INTERRUPTED. None declares nothing and always presses -
        the wall button in the garage is used by somebody who can see the
        door.

        `hold_seconds` is how long NOTHING may act if this press turns out
        to be interrupted, and `open_guard_seconds` how long nothing may
        act after a press that started the door off the floor. Both are
        standing instructions sent on every press: the caller cannot know
        which will apply, because only the sensor read inside the
        implementation settles that.

        An implementation may ignore a pause its hardware makes
        impossible, but it may not invent one of its own - the pause is
        the caller's number, and a second copy here is two numbers nothing
        obliges to agree.
        """

    async def report(self) -> dict:
        """A fresh reading, in the door family's own vocabulary.

        Concrete, and the family's decision rather than each door's: every
        garage door describes itself with a DoorStatus, so a client that
        can read one tile can read them all. An implementation supplies
        refresh() and this follows.

        Identity is not in here; IoTDevice.describe adds it last.
        """
        return (await self.refresh()).as_json()
