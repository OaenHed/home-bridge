"""Which way the door was last travelling.

Its family, and why it is shaped this way, is in garagebridge.doorstate.
"""

from __future__ import annotations

import enum


class Direction(enum.Enum):
    """Which way the opener last travelled. It alternates on every pulse."""

    UP = "up"
    DOWN = "down"
    NONE = "none"
