"""One thing that happened, as it will be read back.

Its family, and why it is shaped this way, is in garagebridge.activity.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    at: str
    device: str
    actor: str
    action: str
    outcome: str
    detail: str = ""
