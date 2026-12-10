"""A driver was asked for a fetch it does not offer.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

class UnknownFetch(Exception):
    """That driver offers no such fetch."""
