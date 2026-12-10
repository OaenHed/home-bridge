"""Builds and signs the request envelope every Meross message uses.

Its family, and why it is shaped this way, is in meross.protocol.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from dataclasses import dataclass, field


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
