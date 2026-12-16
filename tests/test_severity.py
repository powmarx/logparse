"""Tests for logparse.severity."""

import pytest

from logparse.severity import normalize_severity


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("ERR", "error"),
        ("wrn", "warning"),
        ("WARNING", "warning"),
        ("FATAL", "critical"),
        ("TRACE", "debug"),
        ("INFO", "info"),
        ("", "info"),
        ("SOMETHING", "info"),
    ],
)
def test_default_mapping(raw, expected):
    assert normalize_severity(raw) == expected


def test_custom_mapping_takes_precedence():
    assert normalize_severity("STA", {"STA": "warning"}) == "warning"
    assert normalize_severity("ERR", {"ERR": "critical"}) == "critical"
