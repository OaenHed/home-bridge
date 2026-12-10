"""No device by that id.

Its family, and why it is shaped this way, is in garagebridge.catalogue.
"""

from __future__ import annotations

class UnknownDevice(Exception):
    """No device answers to that id."""
