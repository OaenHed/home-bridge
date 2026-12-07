"""Saying which code is running, including when nothing recorded it.

This is a small class with one method, and the test is here because the
method runs at startup on a machine where the alternative to a log line
is sudo and a password nobody holds. A describe() that raised would take
the bridge down for the sake of a label.
"""

from __future__ import annotations

from garagebridge.revision import Revision


def test_a_stamped_tree_says_what_was_staged(tmp_path):
    stamp = tmp_path / "REVISION"
    stamp.write_text("6083fde, staged 2026-12-06 23:00\n", encoding="utf-8")

    assert Revision(stamp).describe() == "6083fde, staged 2026-12-06 23:00"


def test_a_missing_stamp_says_so_rather_than_raising(tmp_path):
    # The honest answer for code that arrived by some other route. It is
    # also what every bridge says before the next deploy, so it has to
    # read as information rather than as a fault.
    said = Revision(tmp_path / "nothing-here").describe()

    assert "unknown" in said
    assert "deploy-to-pi" in said


def test_an_unreadable_stamp_is_the_same_answer(tmp_path):
    # A directory where the file should be. Chmod is not portable enough
    # to test the permission case, and this reaches the same except.
    (tmp_path / "REVISION").mkdir()

    assert "unknown" in Revision(tmp_path / "REVISION").describe()


def test_an_empty_stamp_is_not_an_empty_log_line(tmp_path):
    stamp = tmp_path / "REVISION"
    stamp.write_text("\n\n", encoding="utf-8")

    assert Revision(stamp).describe() == "revision unknown - the stamp was empty"


def test_only_the_first_line_reaches_the_logger(tmp_path):
    # A shell redirect that appended twice, or a hand edit. One line was
    # asked for and one line is what the journal gets.
    stamp = tmp_path / "REVISION"
    stamp.write_text("6083fde, staged now\nand something else\n", encoding="utf-8")

    assert Revision(stamp).describe() == "6083fde, staged now"
