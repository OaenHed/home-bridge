"""The simulated door, as something the admin page can offer to add.

Its family, and why it is shaped this way, is in garagebridge.simulated.
"""

from __future__ import annotations

import logging

from .simulated_door import SimulatedDoor
from ..declared import DeviceSpec
from ..device import Clock
from ..door_controller import DEFAULT_CLOSE_GRACE_SECONDS
from ..drivers import DeviceDriver
from ..fields import BOOLEAN, Field, FieldSet
from ..garagedoor import DOOR_FIELDS, GarageDoor
from ..iot import IoTDevice


# Its own field, and the only one a simulated door has beyond what any
# garage door needs. Optional, because closed is the ordinary case.
SIMULATED_DOOR_FIELDS: FieldSet = DOOR_FIELDS.extend(
    Field(
        name="starts_open",
        label="Starts open",
        kind=BOOLEAN,
        required=False,
        default=False,
    ),
)

class SimulatedDoorDriver(DeviceDriver):
    """Offers a door with no hardware, as a thing you can add on purpose.

    Listed beside the real openers rather than hidden behind a developer
    flag. Adding one is how a client change, a second tile or a whole
    screen gets exercised without the garage moving, and the owner is the
    person who most often wants that.
    """

    def __init__(self, clock: Clock, logger: logging.Logger | None = None) -> None:
        self._clock = clock
        self._log = logger or logging.getLogger(__name__)

    @property
    def model_key(self) -> str:
        return "simulation.door"

    @property
    def family(self) -> str:
        return GarageDoor.KIND

    @property
    def family_label(self) -> str:
        return GarageDoor.LABEL

    @property
    def manufacturer(self) -> str:
        # Not a company. It groups the entry under something a person can
        # recognise in a list of makers, and says plainly that nothing is
        # being driven.
        return "Simulation"

    @property
    def model(self) -> str:
        return "Simulated door"

    @property
    def fields(self) -> FieldSet:
        return SIMULATED_DOOR_FIELDS

    @property
    def probeable(self) -> bool:
        """Nothing to search for, by definition."""
        return False

    @property
    def probe_advice(self) -> str:
        """Not the inherited "ask the manufacturer": there is no
        manufacturer, and nothing to look up. Everything a simulated door
        needs is a decision rather than a fact."""
        return (
            "A simulated door has no hardware, so there is nothing to "
            "search for. Choose the times you want it to pretend to take."
        )

    def build(self, spec: DeviceSpec) -> IoTDevice:
        values = spec.values
        return SimulatedDoor(
            clock=self._clock,
            identifier=spec.identifier,
            name=spec.name,
            open_seconds=float(values.get("open_seconds", 12.0)),
            close_seconds=float(values.get("close_seconds", 11.0)),
            close_grace_seconds=float(
                values.get("close_grace_seconds", DEFAULT_CLOSE_GRACE_SECONDS)
            ),
            starts_open=bool(values.get("starts_open", False)),
            logger=self._log.getChild(f"door.{spec.identifier}"),
        )
