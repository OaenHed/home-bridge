"""One device a search turned up.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Found:
    """One candidate a driver turned up on the network.

    **Always a list, never a single answer, and that is a framework rule
    rather than each driver's choice.** Plenty of houses have two garage
    doors; almost nobody with one security camera has only one. A probe
    that returned "the device" would be right in the easy case and
    silently wrong in the common one - it would pick, and the owner would
    never learn there had been a choice.

    So a driver returns everything it saw, the page shows all of it even
    when there is one, and the owner picks. That also answers the harder
    case: when two were expected and only the wrong one appears, the
    missing one is visible by its absence from a list somebody is looking
    at, instead of being hidden behind an automatic choice.

    `label` and `detail` are what makes that possible, so they have to
    distinguish two of the same product in one house - an address and a
    serial, not just "Garage opener".
    """

    # Stable and unique to this unit, in whatever terms the family uses -
    # a uuid, a serial. The framework matches it against what is already
    # declared to set `already`; it is never shown on its own.
    identity: str
    # One line naming it, and one saying which one it is.
    label: str
    detail: str = ""
    # What picking this would put in the form. Only the fields the probe
    # could actually establish: a device that answers without proving
    # what it is fills in less than one that proves it.
    values: dict = field(default_factory=dict)
    # Whether this is confirmed to be the thing being added. False for
    # something that answered but could not be identified further - shown
    # anyway, because "something is there and I cannot tell what" is a
    # fact worth having when the device you wanted is missing.
    confirmed: bool = True
    # Set by the FRAMEWORK, never by a driver. See DeviceTypes.probe.
    already: bool = False

    def as_json(self) -> dict:
        return {
            "identity": self.identity,
            "label": self.label,
            "detail": self.detail,
            "values": dict(self.values),
            "confirmed": self.confirmed,
            "already": self.already,
        }
