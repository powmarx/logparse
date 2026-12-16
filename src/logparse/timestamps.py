"""
Timestamp helpers.

Time ranges are kept as ISO 8601 strings (for display) and can be converted
to epoch seconds (for numeric comparison and filtering). This module is the
single place that converts between the two, and that parses BSD syslog
timestamps, which carry no year.
"""

import re
from datetime import datetime, timezone

# Keys for the numeric (epoch seconds, UTC) form of a time range.
TS_START_EPOCH_KEY = "ts_start_epoch"
TS_END_EPOCH_KEY = "ts_end_epoch"


_SYSLOG_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun",
         "jul", "aug", "sep", "oct", "nov", "dec"),
        start=1,
    )
}

# BSD syslog timestamp: "Dec 16 07:01:02" or "Dec  6 07:01:02" (no year).
_SYSLOG_TIMESTAMP = re.compile(
    r"^(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+"
    r"(?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})$"
)


def parse_syslog_timestamp(value: str, file_date: datetime | None = None) -> str | None:
    """Convert a BSD syslog timestamp to an ISO 8601 UTC string.

    Syslog timestamps (``Dec 16 07:01:02``) have no year and no timezone, so
    the year comes from ``file_date`` when given, otherwise from the current
    UTC year, and the time is treated as UTC. Month names are matched in
    English regardless of locale.

    Returns None if the value is not a syslog timestamp or is not a valid
    date; never raises.
    """
    if not value or not isinstance(value, str):
        return None
    match = _SYSLOG_TIMESTAMP.match(value.strip())
    if not match:
        return None
    month = _SYSLOG_MONTHS.get(match.group("mon").lower())
    if month is None:
        return None
    year = file_date.year if file_date is not None else datetime.now(timezone.utc).year
    try:
        dt = datetime(
            year,
            month,
            int(match.group("day")),
            int(match.group("hour")),
            int(match.group("minute")),
            int(match.group("second")),
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_to_epoch(value: str | None) -> float | None:
    """Convert an ISO 8601 timestamp to epoch seconds (UTC).

    Accepts the forms produced by the log parser (``2024-01-15T10:30:00Z``)
    as well as offsets (``+03:00``), fractional seconds, a space instead of
    ``T``, and a bare date (``2024-01-15`` → midnight UTC). Naive values are
    treated as UTC.

    Returns None for empty or unparseable input; never raises.
    """
    if not value or not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.endswith(("Z", "z")):
        stripped = stripped[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(stripped)
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def epoch_fields(timestamp_start: str | None, timestamp_end: str | None) -> dict:
    """Build the numeric fields for a time range.

    Only keys whose timestamp parses are included, so a range without a
    usable timestamp simply has no epoch fields (and is excluded from
    time-range queries rather than matched spuriously).
    """
    fields: dict = {}
    start = iso_to_epoch(timestamp_start)
    end = iso_to_epoch(timestamp_end)
    if start is not None:
        fields[TS_START_EPOCH_KEY] = start
    if end is not None:
        fields[TS_END_EPOCH_KEY] = end
    return fields


def parse_time_filter(value: str, param_name: str) -> float:
    """Parse a user-supplied time filter, raising ValueError with a clear message."""
    epoch = iso_to_epoch(value)
    if epoch is None:
        raise ValueError(
            f"{param_name} must be an ISO 8601 timestamp "
            f"(e.g. 2026-04-28T05:00:00Z), got '{value}'."
        )
    return epoch
