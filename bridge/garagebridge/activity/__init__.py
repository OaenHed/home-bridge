"""What happened, per device, in a form the admin page can ask about.

The journal already records all of this, but journalctl is not a thing you
check from a phone in a driveway, and it cannot answer "show me only the
garage" without someone writing a grep. This keeps the same events in a
small, bounded, queryable file.

Deliberately bounded. A door log that grows without limit on a Pi's SD card
is a slow leak that only announces itself when the card fills, so the file
holds a fixed number of recent entries and the oldest fall off. Anybody
needing deep history has the journal, which is rotated by something that
was designed to rotate things.

Times are stored UTC, as everywhere else. The reading of them is local and
that is the page's business, not this file's.
"""

from __future__ import annotations

from .activity_log import ActivityLog
from .activity_log import DEFAULT_LIMIT
from .event import Event
from .the_bridge_itself import TheBridgeItself


__all__ = [
    "DEFAULT_LIMIT",
    "ActivityLog",
    "Event",
    "TheBridgeItself",
]
