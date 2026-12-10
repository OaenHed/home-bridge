"""A device declaration that cannot be honoured.

Its family, and why it is shaped this way, is in garagebridge.declared.
"""

from __future__ import annotations

class DeclarationError(Exception):
    """The saved device list cannot be used as it stands."""
