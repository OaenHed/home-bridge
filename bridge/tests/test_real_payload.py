"""Parsing the response a real msg100 actually sent.

Captured 2026-11-21 from the replacement unit - hardware msg100, chip
rtl8710cm, firmware 7.1.1 - in answer to Appliance.System.All. Trimmed of
the timezone table and identifiers, otherwise verbatim.

It exists because the shape was guessed at twice and wrong twice: first the
channel (1, actually 0), then the namespace (GarageDoor.State, which this
firmware accepts at the TCP level and then never answers). Both cost real
time and one of them may have cost a device. A sample of genuine output is
worth more than any amount of reasoning about the protocol.
"""

from __future__ import annotations

import pytest

from garagebridge.meross.protocol import MerossProtocolError, read_garage_channel

# Verbatim structure, real values for the fields that matter.
REAL_SYSTEM_ALL = {
    "header": {
        "namespace": "Appliance.System.All",
        "method": "GETACK",
        "payloadVersion": 1,
    },
    "payload": {
        "all": {
            "system": {
                "hardware": {
                    "type": "msg100",
                    "subType": "us",
                    "version": "7.0.0",
                    "chipType": "rtl8710cm",
                },
                "firmware": {"version": "7.1.1", "encrypt": 1},
                "online": {"status": 1},
            },
            "digest": {
                "togglex": [{"channel": 0, "onoff": 0, "lmTime": 0}],
                "garageDoor": [{"channel": 0, "open": 1, "lmTime": 9}],
            },
        }
    },
}


def test_the_sensor_is_read_from_a_real_response():
    """open: 1 means NOT fully closed - the reed switch was unattached."""
    assert read_garage_channel(REAL_SYSTEM_ALL, channel=0) is True


def test_channel_one_is_absent_on_this_hardware():
    """The original default, and why it failed so confusingly.

    The error named the channel rather than the namespace, so it read like
    a protocol fault instead of an off-by-one.
    """
    with pytest.raises(MerossProtocolError, match="channel 1 not present"):
        read_garage_channel(REAL_SYSTEM_ALL, channel=1)


def test_a_closed_door_reads_as_closed():
    shut = {"payload": {"all": {"digest": {"garageDoor": [{"channel": 0, "open": 0}]}}}}

    assert read_garage_channel(shut, channel=0) is False


def test_the_garagedoor_state_shape_still_parses():
    """Kept working in case a future firmware answers that namespace."""
    direct = {"payload": {"state": [{"channel": 0, "open": 1}]}}

    assert read_garage_channel(direct, channel=0) is True


def test_an_empty_digest_is_an_error_not_a_closed_door():
    """The dangerous failure: silently reporting 'closed' for no data.

    A door reported shut when nothing is known is how the app ends up
    offering to open a door that is already up.
    """
    empty = {"payload": {"all": {"digest": {}}}}

    with pytest.raises(MerossProtocolError):
        read_garage_channel(empty, channel=0)
