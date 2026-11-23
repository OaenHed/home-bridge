from __future__ import annotations

import hashlib

import pytest
from conftest import FakeClock  # noqa: F401  (keeps sys.path setup in one place)

from garagebridge.meross.protocol import (
    MerossEnvelope,
    MerossProtocolError,
    read_garage_channel,
)


def test_envelope_signature_matches_meross_scheme():
    envelope = MerossEnvelope(key="s3cret")
    message = envelope.build("Appliance.GarageDoor.State", "GET", {})

    header = message["header"]
    expected = hashlib.md5(
        f"{header['messageId']}s3cret{header['timestamp']}".encode("utf-8")
    ).hexdigest()

    assert header["sign"] == expected
    assert header["method"] == "GET"
    assert header["payloadVersion"] == 1


def test_envelope_uses_a_fresh_message_id_each_time():
    envelope = MerossEnvelope(key="s3cret")
    first = envelope.build("ns", "GET", {})["header"]["messageId"]
    second = envelope.build("ns", "GET", {})["header"]["messageId"]
    assert first != second


def test_reads_the_requested_channel_from_a_list():
    response = {"payload": {"state": [{"channel": 0, "open": 1}, {"channel": 1, "open": 0}]}}
    assert read_garage_channel(response, 1) is False
    assert read_garage_channel(response, 0) is True


def test_accepts_a_single_state_object():
    response = {"payload": {"state": {"channel": 1, "open": 1}}}
    assert read_garage_channel(response, 1) is True


def test_missing_channel_names_the_setting_to_fix():
    response = {"payload": {"state": [{"channel": 2, "open": 1}]}}
    with pytest.raises(MerossProtocolError, match="door_channel"):
        read_garage_channel(response, 1)


def test_garbage_response_is_a_protocol_error():
    with pytest.raises(MerossProtocolError):
        read_garage_channel({"payload": {}}, 1)
