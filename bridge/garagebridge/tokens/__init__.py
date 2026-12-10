"""Per-device tokens: who may work the door, individually revocable.

One shared secret across the phone, the car, the widget and any APK handed
to somebody is a single point of failure with no way to withdraw one of
them. This keeps a record per device instead, so losing a phone costs one
revocation rather than a re-key of everything.

Two things are deliberate:

*Only hashes are stored.* The token is shown once, at enrolment, and never
again - not in the file, not in a log, not in an error. A backup of the Pi
therefore does not contain anything that opens the door.

*Last-used is recorded.* A list of devices with dates is self-auditing: an
entry nobody recognises, or one that has not been touched in a year, is
visible rather than silent. That is most of what this buys over a shared
secret.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone


from .device_token import DeviceToken
from .token_store import TOKEN_BYTES
from .token_store import TokenStore
from .token_store import _now
from .token_store import hash_token


__all__ = [
    "hash_token",
    "_now",
    "TOKEN_BYTES",
    "DeviceToken",
    "TokenStore",
    "hash_token",
]


