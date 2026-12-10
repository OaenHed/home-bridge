"""One device as it was declared, before anything was built.

Its family, and why it is shaped this way, is in garagebridge.declared.
"""

from __future__ import annotations

from dataclasses import dataclass
from .declaration_error import DeclarationError


@dataclass(frozen=True)
class DeviceSpec:
    """One declared device: who it is, what builds it, what it was told.

    `model` is a driver's key, not a class name - the string that decides
    which code gets handed the values. Stored rather than inferred so that
    two drivers can offer the same fields without the file becoming
    ambiguous.

    `values` have already been through the driver's own fields, so
    everything in here is a value some field accepted. Nothing validates
    on the way out.
    """

    identifier: str
    name: str
    model: str
    values: dict

    def stored(self) -> dict:
        """The on-disk form, SECRETS AND ALL.

        Named to be hard to mistake for a response body. Anything going to
        a client or a page goes through the driver's field set, which knows
        which values may never be read back - see FieldSet.without_secrets.
        """
        return {
            "id": self.identifier,
            "name": self.name,
            "model": self.model,
            "values": dict(self.values),
        }

    @classmethod
    def from_stored(cls, entry: dict) -> "DeviceSpec":
        try:
            identifier = str(entry["id"])
            name = str(entry["name"])
            model = str(entry["model"])
            values = entry.get("values") or {}
        except (KeyError, TypeError) as missing:
            raise DeclarationError(f"a device entry is incomplete: {missing}") from None
        if not isinstance(values, dict):
            raise DeclarationError(f"device {identifier!r} has malformed values")
        return cls(identifier=identifier, name=name, model=model, values=values)
