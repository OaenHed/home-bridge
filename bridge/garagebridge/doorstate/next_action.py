"""What the opener will do with the next press.

Its family, and why it is shaped this way, is in garagebridge.doorstate.
"""

from __future__ import annotations

import enum


class NextAction(enum.Enum):
    """What the next press is expected to do.

    UNKNOWN is not a failure - it is the honest answer when we have lost
    track, for instance after a restart or after somebody used the remote.
    The press still works; we just will not promise what it does.
    """

    OPEN = "open"
    STOP = "stop"
    CLOSE = "close"
    UNKNOWN = "unknown"
