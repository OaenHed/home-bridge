"""The bridge as the author of an event nobody's device caused.

Its family, and why it is shaped this way, is in garagebridge.activity.
"""

from __future__ import annotations

class TheBridgeItself:
    """The subject of events that happened to no device.

    Enrolling a phone, revoking one, rotating a credential: each happened
    to the bridge rather than to a door, and the log needs a subject for
    them as much as a press does.

    Deliberately NOT an IoTDevice. It controls nothing, and listing it
    among the devices would draw a tile on a screen for something nobody
    can press.

    An object rather than the string "bridge" repeated in six places, so
    its id and its display name cannot drift apart - whatever records an
    event and whatever names it on the page both ask here.
    """

    # On the class, because something other than an instance needs it:
    # the declared-device store refuses this id to a real device, and it
    # has no bridge to ask. One spelling either way.
    IDENTIFIER = "bridge"

    @property
    def identifier(self) -> str:
        return self.IDENTIFIER

    @property
    def name(self) -> str:
        return "Bridge"

    def identify(self) -> dict:
        """The same three terms a device answers with, for the same reader."""
        return {"id": self.identifier, "name": self.name, "kind": "bridge"}
