"""A fetch that was offered, attempted, and did not work.

Its family, and why it is shaped this way, is in garagebridge.drivers.
"""

from __future__ import annotations

class FetchFailed(Exception):
    """The fetch ran and could not get the value.

    Its message is shown to whoever pressed the button, so it must say
    something they can act on and must never carry what they typed - a
    credential in an error ends up in a journal.
    """
