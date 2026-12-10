"""The hardware did not answer.

Its family, and why it is shaped this way, is in garagebridge.device.
"""

from __future__ import annotations

class DeviceUnreachable(Exception):
    """The device did not answer. Distinct from 'the door is in a bad state'."""
