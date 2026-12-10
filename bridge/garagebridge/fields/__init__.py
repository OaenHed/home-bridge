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


from .field import BOOLEAN
from .field import Field
from .field import INTEGER
from .field import NUMBER
from .field import SECRET
from .field import TEXT
from .field_error import FieldError
from .field_fetch import FieldFetch
from .field_set import FieldSet


__all__ = [
    "TEXT",
    "SECRET",
    "NUMBER",
    "INTEGER",
    "BOOLEAN",
    "Field",
    "FieldError",
    "FieldFetch",
    "FieldSet",
    "named",
]


def named(field: Field, **changes) -> Field:
    """A copy of a field with something changed - a default, usually.

    For a level that wants its parent's question with a different answer
    ready: `named(OPEN_SECONDS, default=18.0)`.
    """
    return replace(field, **changes)
