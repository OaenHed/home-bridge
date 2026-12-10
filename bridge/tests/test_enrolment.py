"""Per-device tokens, and who is allowed to mint one.

The model: being on the house network is the credential. That rests on a
fact about this house - guests are on a separate SSID, so nothing but the
owner's own devices has ever been on the main one. These tests pin the
parts that must hold regardless of that.
"""

from __future__ import annotations

import os

import pytest

from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.phrase import EnrolmentPhrase
from garagebridge.token_authenticator import TokenAuthenticator
from garagebridge.tokens import TokenStore, hash_token


@pytest.fixture
def store(tmp_path) -> TokenStore:
    return TokenStore(tmp_path / "devices.json")


def claimed(tmp_path, phrase: str) -> EnrolmentPhrase:
    """A bridge somebody has already claimed, with a known phrase."""
    kept = EnrolmentPhrase(tmp_path / "phrase.json")
    kept.claim(phrase)
    return kept


def test_a_token_is_returned_once_and_only_its_hash_is_kept(store, tmp_path):
    device, token = store.enrol("Brad's phone")

    written = (tmp_path / "devices.json").read_text(encoding="utf-8")
    assert token not in written, "the token itself must never reach the disk"
    assert hash_token(token) in written


def test_each_device_gets_a_different_token(store):
    _, first = store.enrol("phone")
    _, second = store.enrol("car")

    assert first != second


def test_revoking_one_device_leaves_the_others(store):
    phone, phone_token = store.enrol("phone")
    _, car_token = store.enrol("car")

    assert store.revoke(phone.identifier) is True

    assert store.find(phone_token) is None
    assert store.find(car_token) is not None


def test_the_shared_token_keeps_working_once_adopted(store):
    """The migration trap: everything already holding the old token would
    otherwise stop the moment this store starts being consulted."""
    legacy = "a-very-long-pre-existing-shared-token"
    store.adopt("legacy shared token", legacy)

    assert store.find(legacy) is not None


def test_adopting_twice_does_not_duplicate(store):
    legacy = "a-very-long-pre-existing-shared-token"
    store.adopt("legacy", legacy)
    store.adopt("legacy", legacy)

    assert len(store.devices) == 1


def test_tokens_survive_a_restart(tmp_path):
    first = TokenStore(tmp_path / "devices.json")
    _, token = first.enrol("phone")

    second = TokenStore(tmp_path / "devices.json")

    assert second.find(token) is not None


def test_authenticator_names_the_device_that_presented_the_token(store):
    device, token = store.enrol("Polestar")
    auth = TokenAuthenticator(store)

    seen = auth.device_for(f"Bearer {token}")

    assert seen is not None
    assert seen.label == "Polestar"


def test_authenticator_rejects_unknown_and_malformed(store):
    store.enrol("phone")
    auth = TokenAuthenticator(store)

    assert auth.is_valid(None) is False
    assert auth.is_valid("") is False
    assert auth.is_valid("Bearer ") is False
    assert auth.is_valid("Basic abc") is False
    assert auth.is_valid("Bearer not-a-real-token") is False


def test_use_is_recorded_so_a_stale_device_is_visible(store):
    device, token = store.enrol("phone")
    assert device.last_used is None

    TokenAuthenticator(store).device_for(f"Bearer {token}")

    assert store.devices[0].last_used is not None


# -- who may enrol --------------------------------------------------------


def test_the_house_network_may_enrol():
    assert EnrolmentPolicy().permits("192.168.1.101") is True


def test_loopback_may_never_enrol():
    """The structural one.

    A tunnel connects to the bridge over loopback, so every request from
    the public internet arrives looking local. Refusing loopback makes
    remote enrolment impossible by construction rather than by policy -
    there is no header involved, so there is nothing to forge.
    """
    assert EnrolmentPolicy().permits("127.0.0.1") is False
    assert EnrolmentPolicy().permits("::1") is False


def test_the_public_internet_may_not_enrol():
    assert EnrolmentPolicy().permits("8.8.8.8") is False


def test_an_explicit_range_excludes_other_private_addresses():
    policy = EnrolmentPolicy(["192.168.1.0/24"])

    assert policy.permits("192.168.1.5") is True
    assert policy.permits("192.168.9.5") is False
    assert policy.permits("10.0.0.5") is False


def test_nonsense_is_refused_rather_than_crashing():
    assert EnrolmentPolicy().permits("not-an-address") is False
    assert EnrolmentPolicy().permits(None) is False


def test_rotating_the_shared_token_retires_the_old_one(store):
    """Rotation must still mean revocation.

    Before tokens lived in a store, rotating api_token invalidated the old
    secret the moment the service restarted. Adding the new token without
    retiring the old would silently leave two working keys - the opposite
    of what rotating is for.
    """
    store.adopt("legacy shared token", "the-original-shared-token-value")
    store.adopt("legacy shared token", "the-rotated-shared-token-value")

    assert store.find("the-original-shared-token-value") is None
    assert store.find("the-rotated-shared-token-value") is not None


def test_an_enrolled_device_is_untouched_by_rotation(store):
    _, phone = store.enrol("Brad's phone")
    store.adopt("legacy shared token", "first")
    store.adopt("legacy shared token", "second")

    assert store.find(phone) is not None


@pytest.mark.skipif(
    os.name != "posix",
    reason="Windows chmod only toggles a read-only flag; POSIX mode bits "
           "are meaningless there. The Pi is posix, which is where this "
           "file actually lives.",
)
def test_the_store_file_is_not_world_readable(store, tmp_path):
    import stat
    store.enrol("phone")

    mode = stat.S_IMODE((tmp_path / "devices.json").stat().st_mode)

    assert mode & 0o077 == 0, f"group/other can read the device list: {oct(mode)}"


# -- the challenge --------------------------------------------------------


def test_the_network_alone_is_not_enough_when_a_challenge_is_set(tmp_path):
    """The hole this closes.

    A visitor given the wifi password passes the network check forever.
    Requiring a phrase means proximity alone no longer mints a credential
    that works from anywhere.
    """
    policy = EnrolmentPolicy(phrase=claimed(tmp_path, "open sesame"))

    assert policy.permits("192.168.1.101") is True   # proximity: yes
    assert policy.accepts_challenge(None) is False    # intent: no


def test_the_right_phrase_is_accepted(tmp_path):
    policy = EnrolmentPolicy(phrase=claimed(tmp_path, "open sesame"))

    assert policy.accepts_challenge("open sesame") is True
    assert policy.accepts_challenge("  open sesame  ") is True


def test_a_wrong_phrase_is_refused(tmp_path):
    policy = EnrolmentPolicy(phrase=claimed(tmp_path, "open sesame"))

    assert policy.accepts_challenge("Open Sesame") is False
    assert policy.accepts_challenge("open") is False
    assert policy.accepts_challenge("") is False


def test_an_unclaimed_bridge_lets_the_network_decide(tmp_path):
    """The behaviour that existed before phrases, and still the default.

    Claiming the bridge is what turns the phrase into a requirement. Until
    then the network check alone decides, which is correct where nothing
    but the owner's devices has ever been on the main SSID.
    """
    policy = EnrolmentPolicy(phrase=EnrolmentPhrase(tmp_path / "phrase.json"))

    assert policy.wants_challenge is False
    assert policy.accepts_challenge(None) is True


def test_a_challenge_does_not_rescue_an_off_network_request(tmp_path):
    """Both gates, not either. The phrase is not a remote password."""
    policy = EnrolmentPolicy(phrase=claimed(tmp_path, "open sesame"))

    assert policy.accepts_challenge("open sesame") is True
    assert policy.permits("8.8.8.8") is False
    assert policy.permits("127.0.0.1") is False


def test_a_revoked_shared_token_is_not_resurrected_by_a_restart(tmp_path):
    """Revoking the legacy token has to survive a reboot.

    adopt() runs on every start. Because find() skips revoked entries it
    would not see the withdrawn token, and would mint a fresh LIVE entry
    for the same hash - undoing the revocation silently, at a moment
    nobody is watching. Retiring the shared secret is the entire point of
    enrolling real devices.
    """
    legacy = "the-shared-token-from-config"

    first = TokenStore(tmp_path / "devices.json")
    adopted = first.adopt("legacy shared token", legacy)
    assert first.revoke(adopted.identifier) is True

    restarted = TokenStore(tmp_path / "devices.json")
    restarted.adopt("legacy shared token", legacy)

    assert restarted.find(legacy) is None, "the revoked token came back"
    live = [d for d in restarted.devices if not d.revoked]
    assert live == [], "a restart must not create a live entry for it"


def test_enrolled_devices_are_unaffected_by_retiring_the_shared_token(tmp_path):
    store = TokenStore(tmp_path / "devices.json")
    _, phone = store.enrol("Brad's phone", owner="Brad")
    adopted = store.adopt("legacy shared token", "the-shared-token")
    store.revoke(adopted.identifier)

    reopened = TokenStore(tmp_path / "devices.json")
    reopened.adopt("legacy shared token", "the-shared-token")

    assert reopened.find(phone) is not None


def test_re_enrolling_retires_the_credential_it_replaces(store):
    """Otherwise every re-enrol leaves a working key nobody recognises."""
    _, first = store.enrol("Pixel 7", owner="Anna")
    _, second = store.enrol("Pixel 7", owner="Anna")

    retired = store.retire(first)

    assert retired is not None
    assert store.find(first) is None
    assert store.find(second) is not None


def test_retiring_an_unknown_token_is_not_an_error(store):
    """A device whose token was already revoked must still be able to
    enrol - otherwise recovering it means fixing the bridge first."""
    store.enrol("Pixel 7")

    assert store.retire("a-token-this-bridge-never-issued") is None


def test_retiring_an_already_revoked_token_is_not_an_error(store):
    device, token = store.enrol("Pixel 7")
    store.revoke(device.identifier)

    assert store.retire(token) is None


def test_retiring_touches_nothing_else(store):
    _, mine = store.enrol("Pixel 7", owner="Anna")
    _, theirs = store.enrol("Polestar 4", owner="Brad")

    store.retire(mine)

    assert store.find(theirs) is not None
