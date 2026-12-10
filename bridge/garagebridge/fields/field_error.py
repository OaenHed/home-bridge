"""A form was filled in with something unusable.

Its family, and why it is shaped this way, is in garagebridge.fields.
"""

from __future__ import annotations

class FieldError(Exception):
    """A submitted value the field will not accept.

    Carries the field's name so the page can mark the box that is wrong
    rather than showing one message about the whole form.
    """

    def __init__(self, name: str, problem: str) -> None:
        super().__init__(f"{name}: {problem}")
        self.name = name
        self.problem = problem
