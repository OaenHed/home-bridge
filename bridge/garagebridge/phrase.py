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

import json
import secrets
from pathlib import Path

MINIMUM_LENGTH = 6


class PhraseTooShort(ValueError):
    """Not a password, but not a single letter either."""


class AlreadyClaimed(Exception):
    """Claiming is first-run only. After that, changing needs the current."""


class EnrolmentPhrase:
    def __init__(self, path: Path, seed: str = "") -> None:
        self._path = path
        self._phrase = ""
        self._load()
        # config.toml can seed one, for somebody who would rather set it by
        # hand. It claims the bridge exactly as the page would.
        if seed and not self._phrase:
            self._write(seed.strip())

    def _load(self) -> None:
        if not self._path.exists():
            return
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        self._phrase = str(raw.get("phrase", ""))

    def _write(self, phrase: str) -> None:
        if len(phrase) < MINIMUM_LENGTH:
            raise PhraseTooShort(
                f"the phrase must be at least {MINIMUM_LENGTH} characters"
            )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"phrase": phrase}), encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(self._path)
        self._phrase = phrase

    @property
    def is_claimed(self) -> bool:
        return bool(self._phrase)

    def matches(self, offered: str | None) -> bool:
        """Constant-time. An unclaimed bridge matches NOTHING.

        That is the whole point of first-run claim: before it is set there
        is no value that works, rather than one that is published.
        """
        if not self._phrase:
            return False
        if not offered:
            return False
        return secrets.compare_digest(offered.strip(), self._phrase)

    def claim(self, phrase: str) -> None:
        if self._phrase:
            raise AlreadyClaimed("this bridge already has a phrase")
        self._write(phrase.strip())

    def change(self, current: str, replacement: str) -> None:
        if not self.matches(current):
            raise PermissionError("the current phrase is wrong")
        self._write(replacement.strip())
