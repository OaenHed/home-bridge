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
