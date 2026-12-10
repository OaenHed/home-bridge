"""Nobody has a driver for that model.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

class UnknownModel(Exception):
    """Nothing registered answers to that model key."""
