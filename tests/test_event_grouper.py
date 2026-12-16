"""Tests for logparse.event_grouper."""

from logparse.config_models import GroupingRuleConfig, LogSettings
from logparse.event_grouper import EventGrouper
from logparse.log_parser import LogParser


def parse(content):
    return LogParser().parse(content)


def lines(*messages_with_seconds):
    return "".join(
        f"2026-12-15T08:00:{sec:02d}Z {sev} {msg}\n" for sec, sev, msg in messages_with_seconds
    )


def test_empty_input_gives_no_groups():
    assert EventGrouper(LogSettings()).group([]) == []


def test_without_rules_each_event_is_its_own_group():
    events = parse(lines((1, "INFO", "a"), (2, "INFO", "b")))
    groups = EventGrouper(LogSettings()).group(events)
    assert len(groups) == 2
    assert [g.text for g in groups] == ["a", "b"]


def test_consecutive_duplicates_collapse_at_threshold():
    events = parse(lines((1, "INFO", "retry"), (2, "INFO", "retry"), (3, "INFO", "retry"), (4, "INFO", "done")))
    groups = EventGrouper(LogSettings()).group(events)
    assert len(groups) == 2
    assert groups[0].dedup_counts == {"retry": 3}
    assert groups[0].text == "retry [repeated 3x]"


def test_duplicates_below_threshold_stay_separate():
    events = parse(lines((1, "INFO", "retry"), (2, "INFO", "retry")))
    groups = EventGrouper(LogSettings()).group(events)
    assert len(groups) == 2
    assert groups[0].dedup_counts == {}


def test_grouping_rule_joins_start_and_continuations_within_window():
    rules = [GroupingRuleConfig(
        name="reject_lock", start_pattern="rejected", continuation_patterns=["locked"], time_window_ms=2000
    )]
    events = parse(lines((1, "ERROR", "ticket rejected"), (2, "INFO", "gate locked"), (3, "INFO", "next")))
    groups = EventGrouper(LogSettings(), rules).group(events)
    assert len(groups) == 2
    assert [e.message for e in groups[0].events] == ["ticket rejected", "gate locked"]
    assert groups[0].severity == "error"
    assert groups[0].line_start == 1 and groups[0].line_end == 2


def test_grouping_rule_stops_outside_time_window():
    rules = [GroupingRuleConfig(
        name="reject_lock", start_pattern="rejected", continuation_patterns=["locked"], time_window_ms=500
    )]
    events = parse(lines((1, "ERROR", "ticket rejected"), (5, "INFO", "gate locked")))
    groups = EventGrouper(LogSettings(), rules).group(events)
    assert len(groups) == 2


def test_group_line_end_includes_continuation_lines():
    events = parse("2026-12-15T08:00:01Z ERROR boom\n  detail one\n  detail two\n")
    group = EventGrouper(LogSettings()).group(events)[0]
    assert group.line_start == 1
    assert group.line_end == 3
    assert group.text == "boom\n  detail one\n  detail two"
