"""The enrolment phrase, and who is allowed to set it.

Kept in the state directory rather than the config file because the install
is read-only to the service - ProtectSystem=strict, deliberately - so a
phrase in config.toml can only ever be changed with sudo and a restart.
Here it can be changed by somebody who already knows it, which is the
normal way to change a password.

**First-run claim, not a default credential.** An unclaimed bridge has no
phrase and therefore no valid one: nothing is guessable because nothing is
accepted. The admin page offers exactly one action until it is claimed, and
the first person on the house network to do so sets it. That is the same
trust the network check already extends to enrolment, except it is a
one-time window rather than a permanent known secret.

The alternative - shipping "admin" and forcing a change on first login -
was considered and rejected: the window in which the default works is
precisely the window in which nobody has looked at the page.
"""

from __future__ import annotations

from .already_claimed import AlreadyClaimed
from .enrolment_phrase import EnrolmentPhrase
from .enrolment_phrase import MINIMUM_LENGTH
from .phrase_too_short import PhraseTooShort


__all__ = [
    "MINIMUM_LENGTH",
    "AlreadyClaimed",
    "EnrolmentPhrase",
    "PhraseTooShort",
]
