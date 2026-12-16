"""Tests for logparse.line_filter."""

import pytest

from logparse.config_models import LineFilterConfig
from logparse.line_filter import LineFilter


def test_no_filters_includes_everything():
    assert LineFilter([]).filter_line("anything").included is True


def test_exclude_filter():
    f = LineFilter([LineFilterConfig(name="noise", action="exclude", match=r"heartbeat")])
    assert f.filter_line("heartbeat ok").included is False
    assert f.filter_line("request ok").included is True


def test_first_match_by_priority_wins_and_captures_groups():
    f = LineFilter([
        LineFilterConfig(name="exclude_all", action="exclude", match=r".*", priority=900),
        LineFilterConfig(name="keep_errors", action="include", match=r"code=(?P<code>E\d+)", priority=10),
    ])
    kept = f.filter_line("rejected code=E12")
    assert kept.included is True
    assert kept.captured_groups == {"code": "E12"}
    assert f.filter_line("normal line").included is False


def test_default_action_exclude():
    f = LineFilter([], default_action="exclude")
    assert f.filter_line("anything").included is False


def test_invalid_default_action():
    with pytest.raises(ValueError):
        LineFilter([], default_action="drop")


def test_filter_event_uses_message():
    class Event:
        message = "heartbeat ok"

    f = LineFilter([LineFilterConfig(name="noise", action="exclude", match=r"heartbeat")])
    assert f.filter_event(Event()).included is False
