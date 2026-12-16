"""Tests for validation in logparse.config_models."""

import pytest

from logparse.config_models import LineFilterConfig, LogPatternConfig, LogSettings


def test_pattern_requires_timestamp_group():
    with pytest.raises(ValueError, match="timestamp"):
        LogPatternConfig(name="bad", regex=r"(?P<message>.*)", event_type="info")


def test_pattern_name_characters():
    with pytest.raises(ValueError):
        LogPatternConfig(name="bad-name", regex=r"(?P<timestamp>x)", event_type="info")


def test_priority_range():
    with pytest.raises(ValueError):
        LogPatternConfig(name="p", regex=r"(?P<timestamp>x)", event_type="info", priority=1000)


def test_filter_action():
    with pytest.raises(ValueError):
        LineFilterConfig(name="f", action="drop", match=".*")


def test_settings_ranges():
    with pytest.raises(ValueError):
        LogSettings(dedup_threshold=1)
    with pytest.raises(ValueError):
        LogSettings(group_time_window_ms=5)
