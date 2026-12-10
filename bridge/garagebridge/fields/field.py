"""One question on an Add-a-device form.

Its family, and why it is shaped this way, is in garagebridge.fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from .field_error import FieldError
from .field_fetch import FieldFetch


TEXT = "text"


SECRET = "secret"


NUMBER = "number"


INTEGER = "integer"


BOOLEAN = "boolean"


@dataclass(frozen=True)
class Field:
    """One question, and what counts as an answer."""

    name: str
    label: str
    kind: str = TEXT
    # Optional fields are genuinely optional - absent means the default,
    # and the default may be None. `device_mac` is the real example: with
    # it the bridge re-finds a moved device, without it the address is
    # pinned, and both are reasonable.
    required: bool = True
    default: object = None
    # Ghost text. An EXAMPLE, not an instruction.
    placeholder: str = ""
    # Where the answer COMES FROM, for a field whose answer is not in the
    # room - a stopwatch, a one-off command, the label on a box. Shown on
    # hover and nowhere else: a sentence under every input would crowd out
    # the thing somebody is actually looking for, and these are read once
    # in the life of a device.
    #
    # Empty for anything self-evident. "Name" does not need telling.
    help: str = ""
    # Whether a search needs this before its results can be USED. The
    # Meross account key is the example: a device answers a search
    # without one, naming itself but refusing to list its doors, so the
    # search is worth running and the answers are not yet worth picking.
    #
    # Fields marked this way are asked inside the search popup, beside
    # the results, and nothing in that list can be chosen until each has
    # an answer. Filling one re-runs the search, which is how an entry
    # that could only say "something is here" becomes one that names the
    # doors it drives.
    #
    # Deliberately NOT a gate on searching. Requiring it first would
    # mean nobody could see what is on their network until they had gone
    # away and fetched a credential - and with several devices out
    # there, the list is most of the answer on its own.
    needed_to_probe: bool = False
    # How this value can be fetched instead of hunted for. None means
    # the only way to know it is to know it.
    fetch: "FieldFetch | None" = None
    # Whether a search establishes this - an address, a serial, which
    # channel of a multi-door opener. Facts about the hardware rather
    # than decisions about it.
    #
    # The page puts these LAST and does not let them be typed: they come
    # from the device having answered, and a hand-typed uuid is thirty-
    # two characters of opportunity to be subtly wrong. What is left at
    # the top is what somebody actually has to decide - what to call it,
    # how long it takes to move.
    discovered: bool = False

    @property
    def secret(self) -> bool:
        """Whether a saved value may ever be read back out.

        A secret is write-only: accepted on the way in, never returned,
        never logged, and shown to a page that is editing an existing
        device as an empty box rather than a masked one. A masked value
        that round-trips is a value that can be read.
        """
        return self.kind == SECRET

    def as_json(self) -> dict:
        """What the page needs to draw this, and nothing more."""
        described = {
            "name": self.name,
            "label": self.label,
            "kind": self.kind,
            "required": self.required,
        }
        if self.placeholder:
            described["placeholder"] = self.placeholder
        if self.help:
            described["help"] = self.help
        if self.needed_to_probe:
            described["neededToProbe"] = True
        if self.fetch is not None:
            described["fetch"] = self.fetch.as_json()
        if self.discovered:
            described["discovered"] = True
        if self.default is not None:
            described["default"] = self.default
        return described

    def read(self, raw: object) -> object:
        """This field's own value, from whatever the page submitted.

        Raises FieldError rather than guessing. A device built from a
        value nobody checked is a device that fails at the first press,
        by which time the page has said "saved" and the person has gone.

        Absent and empty are the same thing here: an HTML form sends an
        untouched box as an empty string, so treating "" as a value would
        make every optional field mandatory in practice.
        """
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if self.default is not None:
                # A default is an answer, so absence is not a gap. It is
                # also what the page would have submitted - the box is
                # rendered holding it - and a field that the form can
                # always satisfy but a direct caller cannot is a trap for
                # whoever automates this later.
                return self.default
            if self.required:
                raise FieldError(self.name, "is required")
            return None

        if self.kind == BOOLEAN:
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str):
                lowered = raw.strip().lower()
                if lowered in ("true", "yes", "on", "1"):
                    return True
                if lowered in ("false", "no", "off", "0"):
                    return False
            raise FieldError(self.name, "must be true or false")

        if self.kind in (NUMBER, INTEGER):
            # bool is an int in Python, and True would otherwise read as
            # a channel of 1.
            if isinstance(raw, bool):
                raise FieldError(self.name, "must be a number")
            try:
                number = float(raw)
            except (TypeError, ValueError):
                raise FieldError(self.name, "must be a number") from None
            if self.kind == INTEGER:
                if number != int(number):
                    raise FieldError(self.name, "must be a whole number")
                return int(number)
            return number

        return str(raw).strip()
