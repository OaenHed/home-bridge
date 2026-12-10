"""What the bridge needs from a piece of garage hardware, and nothing more.

The MSG100 can do exactly two things: report whether its contact sensor sees
the door fully closed, and ask the opener to move. Everything else - travel
timing, obstruction detection, idempotency - is inference that belongs to
DoorController, not to the device.
"""

from __future__ import annotations

from .clock import Clock
from .device_unreachable import DeviceUnreachable
from .door_device import DoorDevice
from .sensor_reading import SensorReading
from .system_clock import SystemClock


__all__ = [
    "Clock",
    "DeviceUnreachable",
    "DoorDevice",
    "SensorReading",
    "SystemClock",
]
