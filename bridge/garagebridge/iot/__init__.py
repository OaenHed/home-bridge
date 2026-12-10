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

from ..fields import Field, FieldSet


from .io_t_device import IoTDevice
from .probe_result import ProbeResult


__all__ = [
    "IoTDevice",
    "ProbeResult",
    "IDENTITY_FIELDS",
]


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
