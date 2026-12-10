"""That id is already declared.

Its family, and why it is shaped this way, is in garagebridge.declared.
"""

from __future__ import annotations

class DuplicateDevice(Exception):
    """Something already answers to that id."""
