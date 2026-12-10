"""One device's credential, as it is kept.

Its family, and why it is shaped this way, is in garagebridge.tokens.
"""

from __future__ import annotations

from dataclasses import dataclass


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
