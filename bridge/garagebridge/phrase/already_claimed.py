"""That phrase has already been used.

Its family, and why it is shaped this way, is in garagebridge.phrase.
"""

from __future__ import annotations

class AlreadyClaimed(Exception):
    """Claiming is first-run only. After that, changing needs the current."""
