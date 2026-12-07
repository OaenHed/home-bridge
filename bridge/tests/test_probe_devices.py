"""The probe has to look where the devices actually are.

It read `config.doors` - the [[door]] sections - and those have been
empty since devices moved to the admin page and the catalogue beside
the tokens. So `--door garage` answered "no door called 'garage'" about
a door the service had logged itself driving two lines earlier. The
worst kind of wrong: confident, and about the right name.
"""

from __future__ import annotations

import json

from garagebridge.config import BridgeConfig
from garagebridge.meross.probe import _declared


def a_config(tmp_path, devices: list[dict]) -> BridgeConfig:
    (tmp_path / "catalogue.json").write_text(
        json.dumps({"devices": devices}), encoding="utf-8"
    )
    # token_store pins the state directory, which is how every other
    # by-hand command finds the catalogue without $STATE_DIRECTORY.
    return BridgeConfig(
        api_token="x" * 24,
        token_store=str(tmp_path / "devices.json"),
        source_path=str(tmp_path / "config.toml"),
    )


def a_meross(identifier: str = "garage") -> dict:
    return {
        "id": identifier,
        "name": "Garage",
        "model": "meross.msg100",
        "values": {
            "host": "192.168.1.116",
            "device_key": "k",
            "device_uuid": "u",
            "channel": 0,
        },
    }


def test_a_declared_door_is_found_by_its_identifier(tmp_path):
    found = _declared(a_config(tmp_path, [a_meross()]))

    assert [entry[0] for entry in found] == ["garage"]
    assert found[0][2].host == "192.168.1.116"
    assert found[0][2].channel == 0


def test_every_declared_meross_is_offered(tmp_path):
    found = _declared(a_config(tmp_path, [a_meross("garage"), a_meross("right")]))

    assert [entry[0] for entry in found] == ["garage", "right"]


def test_a_simulated_door_is_skipped_rather_than_failing(tmp_path):
    """No address to probe, and not an error either - a simulator beside
    a real door is how a new bay gets tested."""
    simulated = {
        "id": "test",
        "name": "Test door",
        "model": "simulation.door",
        "values": {},
    }

    assert _declared(a_config(tmp_path, [simulated, a_meross()])) [0][0] == "garage"


def test_no_catalogue_is_reported_rather_than_raised(tmp_path):
    # Running from the wrong directory, or before anything is declared.
    # The probe's whole job is to explain things, so it must survive
    # being pointed somewhere empty.
    assert _declared(a_config(tmp_path, [])) == []
