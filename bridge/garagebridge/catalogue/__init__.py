"""Everything this bridge answers for, by id.

Replaces a hard-coded dictionary with one key in it. That dictionary was
honest about being temporary - it said a second device would be "added
here and every consumer learns about it at once" - and this is that,
except the entries now come from configuration rather than from a literal.

**It holds IoTDevice, not DoorController.** Nothing in here knows what a
door is, which is the whole point: when a lock arrives it is added to the
same catalogue and /api/devices lists it without a line changing. The
door-shaped routes ask for a door specifically, and get told no if the id
names something else - see `door`.
"""

from __future__ import annotations

from .catalogue import Catalogue
from .catalogue import LOGGER
from .duplicate_device import DuplicateDevice
from .unknown_device import UnknownDevice
from .wrong_family import WrongFamily


__all__ = [
    "LOGGER",
    "Catalogue",
    "DuplicateDevice",
    "UnknownDevice",
    "WrongFamily",
]
