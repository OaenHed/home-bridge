"""The device answered, but not with something we understand.

Its family, and why it is shaped this way, is in meross.protocol.
"""

from __future__ import annotations

class MerossProtocolError(Exception):
    """The device answered, but not with something we understand."""
