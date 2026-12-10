"""Asked for a door and found something else.

Its family, and why it is shaped this way, is in garagebridge.catalogue.
"""

from __future__ import annotations

from .unknown_device import UnknownDevice


class WrongFamily(Exception):
    """That id exists, but is not the kind of thing being asked for.

    Distinct from UnknownDevice on purpose. "There is no device called
    `front`" and "`front` is a lock, and you asked it to open like a
    door" are different mistakes, and a caller can act on the second.
    """
