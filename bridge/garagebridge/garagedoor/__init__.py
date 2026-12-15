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

from ..fields import NUMBER, Field
from ..iot import IDENTITY_FIELDS, IoTDevice


from .press_interlock import PressInterlock
from .garage_door import GarageDoor
from .press_outcome import PressOutcome
from .press_result import PressResult


__all__ = [
    "PressInterlock",
    "GarageDoor",
    "PressOutcome",
    "PressResult",
    "DOOR_FIELDS",
]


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
