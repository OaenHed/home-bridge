"""The words that let a new device enrol itself once.

Its family, and why it is shaped this way, is in garagebridge.phrase.
"""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from .already_claimed import AlreadyClaimed
from .phrase_too_short import PhraseTooShort


MINIMUM_LENGTH = 6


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
