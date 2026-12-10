"""What every garage door offers, whatever is on the end of the wire.

Its family, and why it is shaped this way, is in garagebridge.garagedoor.
"""

from __future__ import annotations

import abc
from .press_outcome import PressOutcome
from ..doorstate import DoorStatus, NextAction
from ..iot import IoTDevice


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
