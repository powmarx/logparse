"""Tests for logparse.log_parser."""

from datetime import datetime, timezone

import pytest

from logparse.config_models import LineFilterConfig, LogPatternConfig, LogSettings
from logparse.line_filter import LineFilter
from logparse.log_parser import LogParser, extract_date_from_filename

SYSLOG = (
    "Dec 14 02:14:07 web01 systemd[1]: Started backup timer.\n"
    "Dec 14 07:10:33 web01 kernel: ERROR disk sdb: read error\n"
)
ISO = (
    "2026-12-15T08:00:00.112Z INFO service starting\n"
    "2026-12-15T08:01:44.208Z ERROR payment failed\n"
    "Traceback (most recent call last):\n"
    "  File \"payments.py\", line 88, in capture\n"
    "2026-12-15T08:01:49.776Z CRITICAL moved to manual review\n"
)


def test_syslog_lines_are_parsed_with_their_own_time():
    events = LogParser().parse(SYSLOG)
    assert [e.pattern_name for e in events] == ["syslog_standard", "syslog_standard"]
    assert events[0].timestamp == "Dec 14 02:14:07"
    assert events[0].timestamp_iso == "2026-12-14T02:14:07Z"
    assert events[0].message == "Started backup timer."
    assert events[1].severity == "error"
    assert events[1].message == "disk sdb: read error"


def test_syslog_year_comes_from_file_date():
    events = LogParser().parse("Jan  3 10:00:00 host app: hello\n", file_date=datetime(2024, 1, 3, tzinfo=timezone.utc))
    assert events[0].timestamp_iso == "2024-01-03T10:00:00Z"


def test_iso_lines_and_continuation_lines():
    events = LogParser().parse(ISO)
    assert len(events) == 3
    assert events[0].timestamp_iso == "2026-12-15T08:00:00Z"
    assert events[1].severity == "error"
    assert events[1].continuation_lines == [
        "Traceback (most recent call last):",
        '  File "payments.py", line 88, in capture',
    ]
    assert events[2].severity == "critical"
    assert [e.line_number for e in events] == [1, 2, 5]


def test_start_offset_shifts_line_numbers():
    events = LogParser().parse(ISO, start_offset=100)
    assert events[0].line_number == 101


def test_unmatched_optional_groups_are_empty_strings():
    event = LogParser().parse(SYSLOG)[0]
    assert event.severity_raw == ""
    assert event.device_id == ""
    assert event.command_name == ""
    assert event.error_code == ""


def test_custom_pattern_extracts_named_fields():
    pattern = LogPatternConfig(
        name="turnstile_error",
        regex=(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) \| "
            r"(?P<severity>[A-Z]{3}) \| (?P<device_id>[\w-]+) \| "
            r"(?P<message>.*\bcode=(?P<error_code>[A-Z]\d+)\b.*)$"
        ),
        event_type="error",
    )
    line = "2026-12-15 07:30:15.020 | ERR | GATE-A | ticket rejected code=E12 reason=expired\n"
    event = LogParser(patterns=[pattern]).parse(line)[0]
    assert event.device_id == "GATE-A"
    assert event.error_code == "E12"
    assert event.severity == "error"
    assert event.event_type == "error"
    assert event.pattern_name == "turnstile_error"


def test_pattern_priority_lower_value_wins():
    low = LogPatternConfig(name="specific", regex=r"(?P<timestamp>\S+) ERROR (?P<message>.*)", event_type="error", priority=10)
    high = LogPatternConfig(name="generic", regex=r"(?P<timestamp>\S+) (?P<message>.*)", event_type="info", priority=900)
    event = LogParser(patterns=[high, low]).parse("12:00:00 ERROR boom\n")[0]
    assert event.pattern_name == "specific"


def test_line_filter_drops_excluded_lines():
    line_filter = LineFilter([LineFilterConfig(name="drop_debug", action="exclude", match=r"DEBUG")])
    content = "2026-12-15T08:00:00Z INFO keep\n2026-12-15T08:00:01Z DEBUG drop\n"
    events = LogParser(line_filter=line_filter).parse(content)
    assert [e.message for e in events] == ["keep"]


def test_severity_types_treat_unknown_prefix_as_continuation():
    settings = LogSettings(severity_types=["INF", "ERR"])
    pattern = LogPatternConfig(
        name="prefixed", regex=r"^(?P<severity>INF|ERR):(?P<timestamp>\d{2}:\d{2}:\d{2}) (?P<message>.*)$", event_type="info"
    )
    content = "INF:10:00:00 started\nNOTE: extra detail\nERR:10:00:05 failed\n"
    events = LogParser(patterns=[pattern], settings=settings).parse(content)
    assert [e.message for e in events] == ["started", "failed"]
    assert events[0].continuation_lines == ["NOTE: extra detail"]


def test_relative_timestamp_uses_filename_date():
    pattern = LogPatternConfig(
        name="relative", regex=r"^(?P<timestamp>\d{2}:\d{2}:\d{2}:\d{3}) (?P<message>.*)$", event_type="info"
    )
    event = LogParser(patterns=[pattern], filename="app-26-04-28.log").parse("05:01:02:004 hello\n")[0]
    assert event.timestamp_iso == "2026-04-28T05:01:02Z"


def test_unparseable_timestamp_warns_and_uses_current_time(capsys):
    pattern = LogPatternConfig(name="odd", regex=r"^(?P<timestamp>\?\?\?) (?P<message>.*)$", event_type="info")
    LogParser(patterns=[pattern]).parse("??? hello\n")
    assert "Could not parse timestamp" in capsys.readouterr().err


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("app-26-04-28.log", datetime(2026, 4, 28, tzinfo=timezone.utc)),
        ("/var/log/svc-25-12-31.log", datetime(2025, 12, 31, tzinfo=timezone.utc)),
        ("app-26-13-01.log", None),
        ("app.log", None),
    ],
)
def test_extract_date_from_filename(filename, expected):
    assert extract_date_from_filename(filename) == expected
