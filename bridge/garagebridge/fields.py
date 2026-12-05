"""What a device needs to be told about itself, declared by whatever knows.

A field is a question the admin page has to ask before a device can exist -
"which host", "how many seconds", "which channel". The point of this module
is that the questions are declared NEXT TO the code that needs the answers,
not in the page. The page renders whatever it is handed and knows nothing
about garage doors.

**Fields are cumulative down a chain, of any depth.** Every device needs a
name. Every garage door also needs travel times. A Meross garage door also
needs a device key, a uuid and a channel. A future second Meross product
would share the credentials and not the channel, so the chain would gain a
level in the middle - and nothing above or below it would change. That is
why this composes rather than listing two tiers.

A child may redeclare a parent's field by name, and it REPLACES it in
place - same position, new definition. That is how a model with an unusual
default (a slow door, a different channel) says so without restating the
rest. It is deliberately not an error, and deliberately not a duplicate:
the page would otherwise draw the same question twice and the second answer
would win silently.

**Order is parent-first**, which is also the order a person should be asked:
what is it called, then what kind of door, then the wiring. Reversing it
puts a device key above the name.

**A field validates its own value.** The rules live with the declaration, so
there is no second place that knows a channel is a whole number. See
`read`.

**No hint text.** A field carries a `placeholder` - ghost text inside an
empty box, which costs no permanent screen space and vanishes the moment
there is a value. It deliberately has nowhere to put a sentence of
explanation under a field, because that is a label that is always in the
way. If a field needs a paragraph to be understood, the field is wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

TEXT = "text"
SECRET = "secret"
NUMBER = "number"
INTEGER = "integer"
BOOLEAN = "boolean"


class FieldError(Exception):
    """A submitted value the field will not accept.

    Carries the field's name so the page can mark the box that is wrong
    rather than showing one message about the whole form.
    """

    def __init__(self, name: str, problem: str) -> None:
        super().__init__(f"{name}: {problem}")
        self.name = name
        self.problem = problem


@dataclass(frozen=True)
class FieldFetch:
    """How a value can be GOT, for a field whose answer is not to hand.

    Some answers are not knowledge, they are lookups - the Meross account
    key is a string sitting in a cloud account, and the only way to see
    it is to log in. Telling somebody to go and run a command is a
    perfectly good answer right up until they are standing at the form
    without a terminal.

    So a field may declare that it can be fetched, what the fetch needs,
    and what to call the button. The page renders a button and whatever
    inputs are named here; it has no idea what any of them mean. The
    driver does the fetching.

    **What this is NOT.** The inputs here are a means to an end and are
    never stored - a Meross account password is not a device setting,
    and nothing in this bridge has any business keeping one. They are
    sent, used, and dropped; only the value they produce is saved.
    """

    # Which fetch to run. Passed back to the driver, which may offer
    # more than one.
    action: str
    # The button, in one or two words. Buttons sit in rows beside each
    # other and a sentence on one pushes the rest off the line.
    label: str
    # What that button means, on hover. Where the sentence went: it is
    # about to ask for an account password, which is worth explaining,
    # but not worth spending a line of the dialog on forever.
    title: str = ""
    # What the fetch needs. Ordinary fields, rendered the ordinary way,
    # so a fetch needing three things costs the page nothing - and
    # anything worth saying about one of them goes in that field's own
    # `help`, which is a tooltip. There is deliberately nowhere here to
    # put a paragraph: a panel that explains itself in prose is a panel
    # nobody reads and everybody has to scroll past.
    inputs: tuple["Field", ...] = ()

    def as_json(self) -> dict:
        described = {
            "action": self.action,
            "label": self.label,
            "inputs": [field.as_json() for field in self.inputs],
        }
        if self.title:
            described["title"] = self.title
        return described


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


class FieldSet:
    """The fields of one level, plus everything its parents declare.

    Built by handing a level its parent, so a chain assembles itself:

        identity = FieldSet(NAME_FIELD)
        door     = FieldSet(timings, parent=identity)
        meross   = FieldSet(credentials, parent=door)

    Nothing walks the chain but this class, and nothing outside it knows
    how many levels there are.
    """

    def __init__(self, own: tuple[Field, ...], parent: "FieldSet | None" = None) -> None:
        self._own = tuple(own)
        self._parent = parent

    @property
    def fields(self) -> tuple[Field, ...]:
        """Parent-first, with any redeclared field replaced in place."""
        merged: list[Field] = []
        for field in (self._parent.fields if self._parent else ()):
            merged.append(field)
        for field in self._own:
            for index, existing in enumerate(merged):
                if existing.name == field.name:
                    merged[index] = field
                    break
            else:
                merged.append(field)
        return tuple(merged)

    def extend(self, *own: Field) -> "FieldSet":
        """A level below this one. Reads as the chain it builds."""
        return FieldSet(own, parent=self)

    def as_json(self) -> list[dict]:
        return [field.as_json() for field in self.fields]

    def read(self, submitted: dict) -> dict:
        """Every field's own value, or the first FieldError.

        Values not declared by any level are DROPPED, not stored. A page
        that sends something nobody asked for is a page out of step with
        the bridge, and keeping the extra would mean a saved device
        carrying a setting no code reads - the `travel_seconds` mistake,
        which sat in a config file doing nothing for weeks.
        """
        values: dict = {}
        for field in self.fields:
            value = field.read(submitted.get(field.name))
            if value is None and not field.required:
                # Nothing to store. Absent stays absent rather than
                # becoming a null the builder has to re-check.
                continue
            values[field.name] = value
        return values

    def missing_for_probe(self, values: dict) -> tuple[str, ...]:
        """Which answers are still needed before a result can be picked.

        Empty means the search's results are usable. The page turns this
        into whether the entries in the found list can be clicked, and
        into which boxes it puts beside them.

        Computed from the fields rather than asked of the driver, so a
        driver declares which answers it needs and never has to write
        the "do I have them yet" rule. Four drivers writing that rule
        would be three chances to get it wrong.
        """
        wanted = [field for field in self.fields if field.needed_to_probe]
        return tuple(
            field.name
            for field in wanted
            if not str(values.get(field.name, "") or "").strip()
        )

    def without_secrets(self, values: dict) -> dict:
        """The same values, with every secret removed.

        What a listing may show. Masking would mean the real value is
        still in the response and only the page is pretending.
        """
        secrets = {field.name for field in self.fields if field.secret}
        return {
            name: value for name, value in values.items() if name not in secrets
        }


def named(field: Field, **changes) -> Field:
    """A copy of a field with something changed - a default, usually.

    For a level that wants its parent's question with a different answer
    ready: `named(OPEN_SECONDS, default=18.0)`.
    """
    return replace(field, **changes)
