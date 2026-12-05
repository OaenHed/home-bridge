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
import json
import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

TOKEN_BYTES = 32


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_token(token: str) -> str:
    """SHA-256. Not a password hash, and does not need to be.

    A token is 32 random bytes from `secrets`, so there is no dictionary to
    attack and no value in making verification slow - unlike a password,
    which is short and chosen by a human. Making this bcrypt would cost a
    round of work on every single request and buy nothing.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DeviceToken:
    identifier: str
    label: str
    token_hash: str
    created: str
    # Who the device belongs to. The label says WHAT pressed the button;
    # this says WHO. "Pixel 7 pressed the garage" is a fact about a phone,
    # "Anna's Pixel 7" is a fact about the household.
    owner: str = ""
    last_used: str | None = None
    revoked: bool = False

    def describe(self) -> str:
        """For the log. Names the person when one was given."""
        if self.owner:
            return f"{self.label} ({self.owner})"
        return self.label

    def as_json(self) -> dict:
        return {
            "id": self.identifier,
            "label": self.label,
            "owner": self.owner,
            "hash": self.token_hash,
            "created": self.created,
            "lastUsed": self.last_used,
            "revoked": self.revoked,
        }

    def as_listing(self) -> dict:
        """What an administrator is told about this client.

        Separate from as_json(), which is the STORED form and carries the
        token hash - that has no business crossing the wire, even to
        somebody holding the enrolment phrase. Both forms belong to the
        client rather than to whatever writes them out, so neither a route
        nor the store chooses which fields a device shows.
        """
        return {
            "id": self.identifier,
            "label": self.label,
            "owner": self.owner,
            "created": self.created,
            "lastUsed": self.last_used,
            "revoked": self.revoked,
        }

    @staticmethod
    def from_json(raw: dict) -> "DeviceToken":
        return DeviceToken(
            identifier=raw["id"],
            label=raw.get("label", "unnamed"),
            owner=raw.get("owner", ""),
            token_hash=raw["hash"],
            created=raw.get("created", ""),
            last_used=raw.get("lastUsed"),
            revoked=bool(raw.get("revoked", False)),
        )


class TokenStore:
    """The enrolled devices, on disk, written whole on every change.

    A JSON file rather than a database: this holds a handful of rows, is
    read once per request and written only at enrolment, and being
    hand-readable is a feature when the thing it controls is a door.

    Writes go to a temporary file and are renamed over the original, so an
    interrupted write cannot leave a half-written file that locks everyone
    out.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._devices: dict[str, DeviceToken] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        for entry in raw.get("devices", []):
            device = DeviceToken.from_json(entry)
            self._devices[device.identifier] = device

    def _save(self) -> None:
        payload = {"devices": [d.as_json() for d in self._devices.values()]}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        # Hashes only, so this is not catastrophic to read - but nothing
        # else on the machine has any business knowing which devices can
        # open the door, or when each was last used.
        temporary.chmod(0o600)
        temporary.replace(self._path)

    @property
    def devices(self) -> list[DeviceToken]:
        return sorted(self._devices.values(), key=lambda d: d.created)

    def enrol(self, label: str, owner: str = "") -> tuple[DeviceToken, str]:
        """Mint a token. Returned in clear ONCE; only its hash is kept."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        device = DeviceToken(
            identifier=secrets.token_hex(8),
            label=label.strip() or "unnamed",
            owner=owner.strip(),
            token_hash=hash_token(token),
            created=_now(),
        )
        self._devices[device.identifier] = device
        self._save()
        return device, token

    def rotate(self, device: DeviceToken) -> tuple[DeviceToken, str]:
        """Replace one device's credential, keeping WHO it is.

        The same phone, the same car, the same name in the activity log -
        a new secret. Label and owner carry over because rotation is not
        re-enrolment: nobody is being asked who they are again, and losing
        the owner here would quietly turn "Anna's Pixel 7" into "unnamed"
        in the one log that answers who opened the garage at 3am.

        The old entry is revoked rather than deleted, so a token that was
        rotated away cannot come back - see adopt() on why a revoked hash
        must stay revoked - and so the history of what this device has
        held remains readable.

        One save, not two. A crash between minting and revoking would
        otherwise leave both credentials live, which is the one outcome
        rotation exists to prevent.
        """
        token = secrets.token_urlsafe(TOKEN_BYTES)
        replacement = DeviceToken(
            identifier=secrets.token_hex(8),
            label=device.label,
            owner=device.owner,
            token_hash=hash_token(token),
            created=_now(),
        )
        self._devices[device.identifier] = replace(
            self._devices[device.identifier], revoked=True
        )
        self._devices[replacement.identifier] = replacement
        self._save()
        return replacement, token

    def adopt(self, label: str, token: str) -> DeviceToken:
        """Take the shared config token into the store, superseding the last.

        Two jobs. The obvious one: anything already holding that token must
        keep working the moment this store starts being consulted, or the
        an installed client breaks silently.

        The subtle one: ROTATION MUST STILL REVOKE. Rotating api_token used
        to invalidate the old secret the instant the service restarted.
        Once tokens live in a store that is no longer automatic - the new
        token simply gets added and the old entry keeps working forever.
        So adopting under a label retires any previous holder of that
        label, which restores the behaviour rotation is supposed to have.
        """
        existing = self.find(token)
        if existing is not None:
            return existing

        # A token somebody deliberately revoked must STAY revoked.
        #
        # find() skips revoked entries, so without this check the next
        # restart would mint a fresh live entry for the very hash that was
        # just withdrawn - silently undoing the revocation, and doing it at
        # a moment nobody is watching. Retiring the shared token is the
        # whole point of enrolling real devices; it has to survive a reboot.
        retired = self._retired(token)
        if retired is not None:
            return retired

        for identifier, previous in list(self._devices.items()):
            if previous.label == label and not previous.revoked:
                self._devices[identifier] = replace(previous, revoked=True)

        device = DeviceToken(
            identifier=secrets.token_hex(8),
            label=label,
            token_hash=hash_token(token),
            created=_now(),
        )
        self._devices[device.identifier] = device
        self._save()
        return device

    def _retired(self, token: str) -> DeviceToken | None:
        """The revoked entry holding this token, if somebody withdrew it."""
        presented = hash_token(token)
        for device in self._devices.values():
            if device.revoked and secrets.compare_digest(device.token_hash, presented):
                return device
        return None

    def find(self, token: str) -> DeviceToken | None:
        """The live device holding this token, or None.

        Compared by hash with compare_digest so a wrong token takes the
        same time as a right one.
        """
        presented = hash_token(token)
        for device in self._devices.values():
            if device.revoked:
                continue
            if secrets.compare_digest(device.token_hash, presented):
                return device
        return None

    def mark_used(self, device: DeviceToken) -> None:
        """Record that this device was seen, without writing on every call.

        The point of last-used is spotting a device nobody recognises or
        one that stopped being used months ago, and an hour's resolution
        answers both. Writing the file on every request would put a flash
        write on the SD card behind every press for no extra information.
        """
        stamped = replace(device, last_used=_now())
        self._devices[device.identifier] = stamped
        if self._worth_persisting(device.last_used, stamped.last_used):
            self._save()

    @staticmethod
    def _worth_persisting(previous: str | None, current: str | None) -> bool:
        if previous is None or current is None:
            return True
        # ISO timestamps share a prefix to the hour when they are close
        # enough that the difference does not matter.
        return previous[:13] != current[:13]

    def retire(self, token: str) -> DeviceToken | None:
        """Withdraw the entry holding this token, if there is a live one.

        Used when a device re-enrols: it hands back the credential it is
        replacing, so the old one does not linger as a working key nobody
        recognises. Presenting the token is itself the proof of ownership -
        you can only retire a credential you actually hold.

        Returns None when there is nothing to retire, which is NOT a
        failure. A device whose token was already revoked must still be
        able to enrol, or recovering it would mean fixing the bridge
        before you could fix the device.
        """
        holder = self.find(token)
        if holder is None:
            return None
        self.revoke(holder.identifier)
        return holder

    def revoke(self, identifier: str) -> bool:
        device = self._devices.get(identifier)
        if device is None or device.revoked:
            return False
        self._devices[identifier] = replace(device, revoked=True)
        self._save()
        return True
