"""Tests for logparse.timestamps."""

from datetime import datetime, timezone

import pytest

from logparse.timestamps import (
    epoch_fields,
    iso_to_epoch,
    parse_syslog_timestamp,
    parse_time_filter,
)


def test_iso_to_epoch_z_and_offset_agree():
    assert iso_to_epoch("2026-12-15T08:00:00Z") == iso_to_epoch("2026-12-15T05:00:00-03:00")


def test_iso_to_epoch_naive_is_utc():
    expected = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc).timestamp()
    assert iso_to_epoch("2026-12-15 08:00:00") == expected
    assert iso_to_epoch("2026-12-15") == datetime(2026, 12, 15, tzinfo=timezone.utc).timestamp()


@pytest.mark.parametrize("value", ["", None, "not a time", "   "])
def test_iso_to_epoch_invalid_returns_none(value):
    assert iso_to_epoch(value) is None


def test_epoch_fields_skips_unparseable_values():
    assert epoch_fields("2026-12-15T08:00:00Z", "") == {
        "ts_start_epoch": iso_to_epoch("2026-12-15T08:00:00Z")
    }


def test_parse_time_filter_rejects_bad_input():
    with pytest.raises(ValueError, match="since"):
        parse_time_filter("yesterday", "since")


def test_syslog_timestamp_uses_given_year():
    assert parse_syslog_timestamp("Dec 14 02:14:07", datetime(2023, 12, 14, tzinfo=timezone.utc)) == "2023-12-14T02:14:07Z"
    assert parse_syslog_timestamp("Jan  3 10:00:00", datetime(2024, 1, 1, tzinfo=timezone.utc)) == "2024-01-03T10:00:00Z"


@pytest.mark.parametrize("value", ["Foo 14 02:14:07", "Feb 30 00:00:00", "2026-12-14", ""])
def test_syslog_timestamp_rejects_other_forms(value):
    assert parse_syslog_timestamp(value) is None
