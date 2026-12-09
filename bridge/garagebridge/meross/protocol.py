"""The Meross local LAN wire format.

Meross devices accept commands over plain HTTP on the local network, with
each message signed by an MD5 of the message id, the device's key and the
timestamp. The key is per-account and is retrieved once from Meross's cloud
(see keyfetch.py); after that the device never needs the internet again,
and neither do we.

This is a community-derived protocol, not a published one. It is stable and
widely used, but it is not a contract Meross owes us - see README.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field

NAMESPACE_SYSTEM_ALL = "Appliance.System.All"
NAMESPACE_GARAGE_STATE = "Appliance.GarageDoor.State"

# What the module believes about the door's timing, as opposed to where
# the door is. A GET, which moves nothing.
#
# It is here because of a press that did nothing: a second close sent
# four seconds after the first produced no movement, and the same
# command twenty-eight seconds later worked. If this namespace reports a
# transit duration, that number is the window inside which the module
# considers a repeat of a state it is already acting on to be nothing
# worth doing - and the bridge has to stop sending one.
NAMESPACE_GARAGE_CONFIG = "Appliance.GarageDoor.Config"

# The keys that namespace is expected to answer with, and the reason
# both are read rather than one.
#
# The Meross app offers a single "door open/close duration" slider, so
# on any module somebody has configured these two are the same number.
# They are separate fields in the firmware, though, so the longer is
# taken: the window being modelled is how long the module goes on acting
# on what it was last told, and under-stating it sends a press that is
# silently dropped.
#
# EXPECTED, not established. Nothing here has seen this firmware's
# answer - the sibling State namespace accepts a GET and never replies,
# so it may offer nothing at all. A payload that carries neither key is
# logged whole and changes nothing; see MerossLanDoorDevice.
GARAGE_CONFIG_DURATION_KEYS = ("doorOpenDuration", "doorCloseDuration")

# Above this, the number is milliseconds.
#
# The app sets the slider in steps of five seconds and tops out well
# short of a minute, so there is no door on earth whose duration is a
# four-figure number of seconds. A firmware reporting 15000 means 15s.
GARAGE_CONFIG_MILLIS_ABOVE = 1000


class MerossProtocolError(Exception):
    """The device answered, but not with something we understand."""


@dataclass(frozen=True)
class MerossEnvelope:
    """Builds and signs the request envelope every Meross message uses."""

    key: str
    sender: str = field(default="/app/garagebridge/subscribe")

    def build(self, namespace: str, method: str, payload: dict) -> dict:
        message_id = secrets.token_hex(16)
        timestamp = int(time.time())
        signature = hashlib.md5(
            f"{message_id}{self.key}{timestamp}".encode("utf-8")
        ).hexdigest()
        return {
            "header": {
                "messageId": message_id,
                "namespace": namespace,
                "method": method,
                "payloadVersion": 1,
                "from": self.sender,
                "timestamp": timestamp,
                "timestampMs": 0,
                "sign": signature,
            },
            "payload": payload,
        }


def describe_digest(response: dict) -> str:
    """Everything the module says about itself, as it said it.

    DIAGNOSTIC, and meant to be removed. It exists because of a press
    that did nothing: the bridge reduced this response to one boolean -
    is the door shut - the moment it arrived, so every other thing the
    module reports about its own state was discarded unread, including
    whatever it says while it is part way through doing something.

    The one capture we have was taken with the door AT REST, which is
    exactly the state in which a transition flag would be absent. So the
    question "does this firmware tell us it is busy" has never been
    asked, and the only honest way to ask it is to write down what the
    device actually sends while the door is moving.

    Raw rather than parsed, deliberately. A parser written against a
    guess turns an unexpected field into an error instead of evidence,
    and an unexpected field is the entire point of looking.
    """
    try:
        digest = response["payload"]["all"]["digest"]
    except (KeyError, TypeError):
        return "no digest"
    if not isinstance(digest, dict):
        return f"digest is not an object: {digest!r}"
    try:
        return json.dumps(digest, separators=(",", ":"), sort_keys=True)
    except (TypeError, ValueError):
        return repr(digest)


def read_garage_channel(response: dict, channel: int) -> bool:
    """Pull one channel's `open` flag out of a device response.

    Accepts either shape, because the two namespaces answer differently:

        {"state": [...]}                      Appliance.GarageDoor.State
        {"all": {"digest": {"garageDoor": [...]}}}   Appliance.System.All

    We ask for the second one. See lan_device.read for why.

    The device reports a list of channels even though an MSG100 only drives
    one. Returns True when the sensor says the door is NOT fully closed.
    """
    payload = response.get("payload")
    if not isinstance(payload, dict):
        raise MerossProtocolError(f"no payload in response: {response!r}")

    entries = payload.get("state")
    if entries is None:
        digest = payload.get("all", {})
        if isinstance(digest, dict):
            digest = digest.get("digest", {})
        if isinstance(digest, dict):
            entries = digest.get("garageDoor")

    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        raise MerossProtocolError(f"no garage state in payload: {payload!r}")

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("channel") == channel:
            return bool(entry.get("open"))

    raise MerossProtocolError(
        f"channel {channel} not present in {entries!r} - check door_channel in config"
    )


def read_repeat_window(response: dict, channel: int) -> float | None:
    """How long the module goes on acting on the command it was last given.

    The number behind the "door open/close duration" slider in the
    Meross app, read from the module that holds it. It is the window
    inside which a repeat of a state the module is already acting on is
    dropped - not refused, not sent in error, simply ignored - which is
    why a door stopped part way would not reverse.

    None means the module did not say. That is a real answer and not a
    failure: nothing has ever seen this firmware's reply, the sibling
    State namespace accepts a GET and never answers at all, and a
    parser that raised on an unexpected shape would turn the evidence
    into an error message. The caller logs the payload whole and goes on
    withholding nothing, which is the behaviour there was before any of
    this.

    Seconds, converted. The firmware is expected to report milliseconds;
    see GARAGE_CONFIG_MILLIS_ABOVE for why a bare integer is not
    ambiguous in practice.
    """
    payload = response.get("payload")
    if not isinstance(payload, dict):
        return None

    entries = payload.get("config")
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return None

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        # A single-channel module may not bother naming its channel.
        if "channel" in entry and entry["channel"] != channel:
            continue
        durations = [
            float(entry[key])
            for key in GARAGE_CONFIG_DURATION_KEYS
            if isinstance(entry.get(key), (int, float))
        ]
        if not durations:
            continue
        longest = max(durations)
        if longest > GARAGE_CONFIG_MILLIS_ABOVE:
            longest /= 1000.0
        return longest

    return None
