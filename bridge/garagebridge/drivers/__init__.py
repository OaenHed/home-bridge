"""Every kind of device this bridge can be told to control.

A driver is the pairing of two things that must never be apart: the code
that talks to a particular product, and the list of what that product needs
to be told. They live together - in `meross/driver.py`, in `simulated.py` -
so that adding a second opener brand means writing one class, registering
it, and touching nothing else. No branch in the API, no case in the page, no
field list anywhere but in the driver.

**The dropdowns are projections of this list, not tables of their own.** The
page asks for a device type, then a manufacturer, then a model; all three
answers are derived by grouping the registered drivers. Nothing anywhere
holds a hand-written list of manufacturers, so a list cannot go stale and
cannot offer something with nothing behind it. There is exactly one device
type today - a garage door - and the page will say so, because that is the
truth. A dropdown offering washing machines leads somebody to a dead end.

**Fields are cumulative and the driver declares only its own.** See
fields.py: the chain runs identity -> family -> product, with room for any
number of levels between. A driver that wanted to share credential fields
with a sibling product would put them in a level between the family and
itself, and nothing above or below would notice.

**Registered explicitly, in the composition root.** `DeviceTypes` is handed
its drivers by service.py rather than discovering them by import side
effect. A registry that fills itself when a module happens to be imported
cannot be read to find out what is in it, and cannot be given a different
set by a test.
"""

from __future__ import annotations

from .device_driver import DeviceDriver
from .device_types import DeviceTypes
from .fetch_failed import FetchFailed
from .found import Found
from .unknown_fetch import UnknownFetch
from .unknown_model import UnknownModel


__all__ = [
    "DeviceDriver",
    "DeviceTypes",
    "FetchFailed",
    "Found",
    "UnknownFetch",
    "UnknownModel",
]
