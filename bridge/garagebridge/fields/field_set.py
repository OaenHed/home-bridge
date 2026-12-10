"""The whole form, built up a rung at a time.

Its family, and why it is shaped this way, is in garagebridge.fields.
"""

from __future__ import annotations

from .field import Field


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
