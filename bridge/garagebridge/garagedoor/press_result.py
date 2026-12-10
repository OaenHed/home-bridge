"""How a press ended.

Its family, and why it is shaped this way, is in garagebridge.garagedoor.
"""

from __future__ import annotations

import enum


class PressResult(enum.Enum):
    """How a press ended. Five answers, and none interchangeable."""

    PRESSED = "pressed"
    OFFLINE = "offline"
    # The press declared an intent the door disagreed with. Nothing was
    # pulsed. Pressing again goes through - see Interruption.
    INTERRUPTED = "interrupted"
    # A press that arrived during the hold an interruption opened. Nothing
    # was pulsed and nothing was queued.
    #
    # This is a SEPARATE result from INTERRUPTED because it answers a
    # different question. Interrupted means "the door is not what you
    # think". Held means "you have already been told that, and the pause
    # is not over". A client that cannot tell them apart cannot say
    # anything useful about either.
    HELD = "held"
    # The door is already travelling and this hardware cannot interrupt
    # it. Nothing was sent, and nothing would have arrived if it had
    # been - an MSG100 takes a position and a moving door has none left
    # to give it. See garagebridge.presses.
    #
    # Separate from HELD, which is a PAUSE and ends. This is not a
    # pause: there is nothing to wait for except the door arriving, and
    # the reason a client shows is different in kind - "it is closing"
    # rather than "wait a moment".
    UNREACHABLE_WHILE_MOVING = "moving"
