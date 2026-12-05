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

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_LIMIT = 200


class TheBridgeItself:
    """The subject of events that happened to no device.

    Enrolling a phone, revoking one, rotating a credential: each happened
    to the bridge rather than to a door, and the log needs a subject for
    them as much as a press does.

    Deliberately NOT an IoTDevice. It controls nothing, and listing it
    among the devices would draw a tile on a screen for something nobody
    can press.

    An object rather than the string "bridge" repeated in six places, so
    its id and its display name cannot drift apart - whatever records an
    event and whatever names it on the page both ask here.
    """

    # On the class, because something other than an instance needs it:
    # the declared-device store refuses this id to a real device, and it
    # has no bridge to ask. One spelling either way.
    IDENTIFIER = "bridge"

    @property
    def identifier(self) -> str:
        return self.IDENTIFIER

    @property
    def name(self) -> str:
        return "Bridge"

    def identify(self) -> dict:
        """The same three terms a device answers with, for the same reader."""
        return {"id": self.identifier, "name": self.name, "kind": "bridge"}


@dataclass(frozen=True)
class Event:
    at: str
    device: str
    actor: str
    action: str
    outcome: str
    detail: str = ""


class ActivityLog:
    def __init__(self, path: Path, limit: int = DEFAULT_LIMIT) -> None:
        self._path = path
        self._limit = limit
        self._events: list[Event] = []
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            # A corrupt log must not stop the door working. Losing history
            # is an inconvenience; refusing to open the garage is not.
            return
        self._events = [Event(**entry) for entry in raw.get("events", [])]

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"events": [asdict(e) for e in self._events]}
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload), encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(self._path)

    def record(
        self,
        device: str,
        actor: str,
        action: str,
        outcome: str,
        detail: str = "",
    ) -> None:
        self._events.append(
            Event(
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                device=device,
                actor=actor,
                action=action,
                outcome=outcome,
                detail=detail,
            )
        )
        if len(self._events) > self._limit:
            self._events = self._events[-self._limit :]
        self._save()

    def recent(self, device: str | None = None, limit: int = 50) -> list[dict]:
        """Newest first, optionally for one device only."""
        chosen = self._events
        if device:
            chosen = [e for e in chosen if e.device == device]
        return [asdict(e) for e in reversed(chosen[-limit:])]
