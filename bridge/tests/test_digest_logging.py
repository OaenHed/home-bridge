"""Writing down what the module says, rather than one bit of it.

A press did nothing and there was no way to tell which of three things
had happened, because the bridge reduced the device's whole answer to a
single boolean - is the door shut - the instant it arrived. Everything
the module reports about its own state went unread, including anything
it might say while it is part way through doing something.

These tests pin the one property that matters for evidence: it never
raises, whatever the device sends. A diagnostic that can throw is a
diagnostic that disappears exactly when the thing it was watching for
finally happens.
"""

from __future__ import annotations

import json

from garagebridge.meross.protocol import describe_digest

REAL = {
    "payload": {
        "all": {
            "system": {"firmware": {"version": "7.1.1"}},
            "digest": {
                "togglex": [{"channel": 0, "onoff": 0, "lmTime": 0}],
                "garageDoor": [{"channel": 0, "open": 1, "lmTime": 9}],
            },
        }
    }
}


def test_the_whole_digest_is_written_down():
    said = describe_digest(REAL)

    # Both channels, not just the door: togglex carries the relay's own
    # onoff and timestamp, which is the other half of "did it fire".
    assert "garageDoor" in said
    assert "togglex" in said
    assert json.loads(said)["garageDoor"][0]["open"] == 1


def test_an_unknown_field_survives_rather_than_being_dropped():
    """The entire point of looking. A parser written against a guess
    turns the interesting case into an error message."""
    moving = {
        "payload": {"all": {"digest": {"garageDoor": [
            {"channel": 0, "open": 1, "lmTime": 9, "execute": 1}
        ]}}}
    }

    assert json.loads(describe_digest(moving))["garageDoor"][0]["execute"] == 1


def test_a_response_with_no_digest_says_so():
    assert describe_digest({"payload": {}}) == "no digest"
    assert describe_digest({}) == "no digest"


def test_a_digest_that_is_not_an_object_is_reported_not_raised():
    assert "not an object" in describe_digest({"payload": {"all": {"digest": []}}})


def test_something_unserialisable_still_produces_a_line():
    # Nothing on the wire can do this - it arrives as JSON - but the
    # rule is that this function cannot be the thing that fails.
    class Odd:
        pass

    said = describe_digest({"payload": {"all": {"digest": {"x": Odd()}}}})
    assert said
