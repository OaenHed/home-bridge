"""That id is already taken.

Its family, and why it is shaped this way, is in garagebridge.catalogue.
"""

from __future__ import annotations

class DuplicateDevice(Exception):
    """Something in here already answers to that id."""
