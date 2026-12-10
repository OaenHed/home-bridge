"""A button beside a field that goes and finds its value.

Its family, and why it is shaped this way, is in garagebridge.fields.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Only for the annotation on `inputs`. Field holds a FieldFetch and
    # a FieldFetch holds Fields, so one of the two has to be a name
    # rather than an import - see `from __future__ import annotations`.
    from .field import Field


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
