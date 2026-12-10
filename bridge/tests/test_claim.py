"""First-run claim: no default credential, ever.

The alternative considered was shipping a known phrase like "admin" and
forcing a change at first login. It was rejected for one reason: the window
in which the default works is exactly the window in which nobody has looked
at the page. A bridge nobody administers would keep a publicly guessable
credential that mints devices able to open a garage door.

So an unclaimed bridge accepts NOTHING. There is no value to guess because
there is no value. The first person on the house network claims it, which
is the same trust the network check already extends to enrolment - except
it happens once rather than standing open forever.
"""

from __future__ import annotations

import pytest

from garagebridge.enrolment_policy import EnrolmentPolicy
from garagebridge.phrase import (
    AlreadyClaimed,
    EnrolmentPhrase,
    PhraseTooShort,
)


@pytest.fixture
def phrase(tmp_path) -> EnrolmentPhrase:
    return EnrolmentPhrase(tmp_path / "phrase.json")


def test_an_unclaimed_bridge_matches_nothing(phrase):
    """The property the whole design rests on."""
    assert phrase.is_claimed is False
    for guess in ("admin", "password", "", "garage", None):
        assert phrase.matches(guess) is False, f"{guess!r} must not work"


def test_claiming_sets_it(phrase):
    phrase.claim("open sesame")

    assert phrase.is_claimed is True
    assert phrase.matches("open sesame") is True


def test_a_bridge_can_only_be_claimed_once(phrase):
    """Otherwise it is not a claim, it is a reset anybody can perform."""
    phrase.claim("open sesame")

    with pytest.raises(AlreadyClaimed):
        phrase.claim("something else")

    assert phrase.matches("open sesame") is True


def test_a_trivially_short_phrase_is_refused(phrase):
    with pytest.raises(PhraseTooShort):
        phrase.claim("abc")

    assert phrase.is_claimed is False, "a refused claim must not half-apply"


def test_changing_needs_the_current_phrase(phrase):
    phrase.claim("open sesame")

    with pytest.raises(PermissionError):
        phrase.change("wrong", "new phrase")

    assert phrase.matches("open sesame") is True


def test_changing_works_with_the_current_phrase(phrase):
    phrase.claim("open sesame")
    phrase.change("open sesame", "a new phrase")

    assert phrase.matches("a new phrase") is True
    assert phrase.matches("open sesame") is False


def test_it_survives_a_restart(tmp_path):
    EnrolmentPhrase(tmp_path / "phrase.json").claim("open sesame")

    assert EnrolmentPhrase(tmp_path / "phrase.json").matches("open sesame") is True


def test_config_can_seed_it_for_somebody_who_prefers_a_file(tmp_path):
    seeded = EnrolmentPhrase(tmp_path / "phrase.json", seed="from the config")

    assert seeded.is_claimed is True
    assert seeded.matches("from the config") is True


def test_a_seed_does_not_overwrite_a_claimed_bridge(tmp_path):
    """Otherwise editing config.toml would silently reset the phrase."""
    EnrolmentPhrase(tmp_path / "phrase.json").claim("chosen on the page")

    reopened = EnrolmentPhrase(tmp_path / "phrase.json", seed="from the config")

    assert reopened.matches("chosen on the page") is True
    assert reopened.matches("from the config") is False


def test_claiming_turns_the_phrase_into_a_requirement(tmp_path):
    """Before: the network decides. After: network AND phrase."""
    kept = EnrolmentPhrase(tmp_path / "phrase.json")
    policy = EnrolmentPolicy(phrase=kept)

    assert policy.accepts_challenge(None) is True

    kept.claim("open sesame")

    assert policy.accepts_challenge(None) is False
    assert policy.accepts_challenge("open sesame") is True


def test_the_file_is_not_world_readable(tmp_path):
    import os
    import stat

    if os.name != "posix":
        pytest.skip("Windows chmod only toggles a read-only flag")

    path = tmp_path / "phrase.json"
    EnrolmentPhrase(path).claim("open sesame")

    assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0
