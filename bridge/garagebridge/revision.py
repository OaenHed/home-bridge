"""Which code this bridge is actually running."""

from __future__ import annotations

from pathlib import Path


class Revision:
    """What was deployed, for somebody reading the journal.

    **Why this exists, specifically.** "Is the fix on the Pi?" was asked
    twice and could not be answered either time. The code lives in
    ``/opt/garagebridge``, owned by the service account and readable only
    by root, and ``sudo`` on that Pi needs a password nobody has to hand -
    so grepping the deployed file for the change is not available. The
    journal IS readable without root, which makes a line at startup the
    one place the answer can live.

    Circumstantial evidence was all that remained: a staging timestamp,
    a service restart eighteen minutes later, and a log line that may or
    may not have predated the change. That is guessing about the
    behaviour of a thing attached to a garage door.

    A revision rather than a version number, and not the constant that
    was in question. A version has to be remembered and bumped; the
    thing somebody actually wants is "which commit", and it answers
    every future question of this shape instead of only the one that
    prompted it.

    The file is written at STAGING time by ``tools/deploy-to-pi.sh``,
    which is the only moment anything knows what the working tree was -
    the Pi has no checkout, no git, and no way to find out for itself.
    So a missing file is an honest answer too: this code arrived by some
    other route, and whatever it is, nothing recorded it.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def describe(self) -> str:
        """One line, always. Never raises: this runs at startup."""
        try:
            stamp = self._path.read_text(encoding="utf-8").strip()
        except OSError:
            # Missing, unreadable, a directory. All the same answer, and
            # the answer is not an exception - a bridge that would not
            # start because it could not describe itself would be a
            # worse failure than not knowing.
            return "revision unknown - not staged by tools/deploy-to-pi.sh"
        if not stamp:
            return "revision unknown - the stamp was empty"
        # The first line only. A stamp somebody has edited by hand, or
        # one a shell redirect appended to twice, should not put three
        # lines through the logger.
        return stamp.splitlines()[0].strip()
