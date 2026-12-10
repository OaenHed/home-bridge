"""The config file says something the bridge cannot act on.

Its family, and why it is shaped this way, is in garagebridge.config.
"""

from __future__ import annotations

class ConfigError(Exception):
    pass
