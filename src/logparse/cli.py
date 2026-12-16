"""Command line interface: parse a log file and print events as JSON lines."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Sequence

from logparse.config_loader import ConfigError, PatternConfig, load_config
from logparse.config_models import LogPatternConfig, LogSettings
from logparse.content_transform import ContentTransform
from logparse.event_grouper import EventGroup, EventGrouper
from logparse.line_filter import LineFilter
from logparse.log_parser import _DEFAULT_PATTERNS, LogEvent, LogParser
from logparse.log_pipeline import LogPipeline

SEVERITY_LEVELS = ("debug", "info", "warning", "error", "critical")
_SEVERITY_RANK = {level: rank for rank, level in enumerate(SEVERITY_LEVELS)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="logparse",
        description=(
            "Parse a log file and print the parsed events as JSON lines. "
            "Without --pattern, --regex or --config, the built-in syslog and "
            "ISO 8601 timestamp patterns are used."
        ),
    )
    parser.add_argument(
        "file",
        metavar="FILE",
        nargs="?",
        help="log file to parse, or - for stdin (required unless --list-patterns)",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--pattern",
        metavar="NAME",
        help="use only the pattern with this name (built-in or from --config)",
    )
    source.add_argument(
        "--regex",
        metavar="REGEX",
        help="use this regular expression, which must contain a (?P<timestamp>...) group",
    )
    parser.add_argument(
        "--config",
        metavar="FILE",
        help="JSON pattern configuration file (patterns and settings)",
    )
    parser.add_argument(
        "--group",
        action="store_true",
        help="print event groups (built with the grouping rules from --config) instead of events",
    )
    parser.add_argument(
        "--dedup",
        action="store_true",
        help=(
            "collapse runs of consecutive identical messages that reach the dedup "
            "threshold, adding a repeat count"
        ),
    )
    parser.add_argument(
        "--min-severity",
        metavar="LEVEL",
        choices=SEVERITY_LEVELS,
        help="only print events at this severity or higher: " + ", ".join(SEVERITY_LEVELS),
    )
    parser.add_argument(
        "--list-patterns",
        action="store_true",
        help="list the available pattern names and exit",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    return parser


def _version() -> str:
    from logparse import __version__

    return __version__


def _read_input(path: str) -> tuple[str, str]:
    """Return (content, filename). The filename is used for date extraction."""
    if path == "-":
        return sys.stdin.read(), ""
    file_path = Path(path)
    return file_path.read_text(encoding="utf-8", errors="replace"), file_path.name


def _select_patterns(
    args: argparse.Namespace, config: PatternConfig | None
) -> list[LogPatternConfig]:
    available = list(config.patterns) if config and config.patterns else list(_DEFAULT_PATTERNS)
    if args.regex is not None:
        try:
            re.compile(args.regex)
        except re.error as exc:
            raise ConfigError(f"invalid --regex: {exc}") from exc
        try:
            return [
                LogPatternConfig(name="custom_regex", regex=args.regex, event_type="info")
            ]
        except ValueError as exc:
            raise ConfigError(f"invalid --regex: {exc}") from exc
    if args.pattern is not None:
        # A name from --config wins; built-in names stay usable with --config.
        candidates = available + [p for p in _DEFAULT_PATTERNS if p not in available]
        for pattern in candidates:
            if pattern.name == args.pattern:
                return [pattern]
        names = ", ".join(p.name for p in candidates)
        raise ConfigError(f"unknown pattern '{args.pattern}'; available patterns: {names}")
    return available


def _meets_severity(severity: str, minimum: str | None) -> bool:
    if minimum is None:
        return True
    return _SEVERITY_RANK.get(severity, 1) >= _SEVERITY_RANK[minimum]


def _event_record(event: LogEvent, repeat: int | None = None) -> dict:
    record = asdict(event)
    if repeat is not None:
        record["repeat_count"] = repeat
    return record


def _dedup_records(events: list[LogEvent], settings: LogSettings) -> list[dict]:
    """Collapse consecutive duplicates using the grouper's own dedup step."""
    grouper = EventGrouper(settings=settings)
    records = []
    for event, count in grouper._deduplicate(events):
        if count > 1:
            # The grouper keeps only the first event of a collapsed run.
            event = replace(event, continuation_lines=[])
        records.append(_event_record(event, count))
    return records


def _group_records(
    events: list[LogEvent], settings: LogSettings, dedup: bool
) -> list[dict]:
    """Build one record per group.

    With ``dedup``, this is exactly EventGrouper.group(): runs of consecutive
    identical messages are collapsed and reported in ``dedup_counts``.
    Without it, dedup is switched off so every event stays in its group.
    """
    if not events:
        return []
    grouper = EventGrouper(settings, settings.grouping_rules or None)
    if not dedup:
        # No run can be longer than the event list, so nothing is collapsed.
        grouper._dedup_threshold = len(events) + 1
    return [_group_record(group) for group in grouper.group(events)]


def _group_record(group: EventGroup) -> dict:
    return {
        "line_start": group.line_start,
        "line_end": group.line_end,
        "timestamp_start": group.timestamp_start,
        "timestamp_end": group.timestamp_end,
        "severity": group.severity,
        "event_type": group.event_type,
        "device_id": group.device_id,
        "error_code": group.error_code,
        "dedup_counts": group.dedup_counts,
        "text": group.text,
        "events": [asdict(event) for event in group.events],
    }


def run(args: argparse.Namespace, out=None, err=None) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    try:
        config = load_config(args.config) if args.config else None
        patterns = _select_patterns(args, config)
    except ConfigError as exc:
        print(f"logparse: error: {exc}", file=err)
        return 2

    if args.list_patterns:
        for pattern in patterns:
            print(pattern.name, file=out)
        return 0

    try:
        content, filename = _read_input(args.file)
    except OSError as exc:
        print(f"logparse: error: cannot read '{args.file}': {exc.strerror}", file=err)
        return 2

    settings = config.settings if config else LogSettings()
    line_filter = (
        LineFilter(settings.line_filters, settings.default_filter_action)
        if settings.line_filters or settings.default_filter_action != "include"
        else None
    )
    log_parser = LogParser(
        patterns=patterns,
        settings=settings,
        severity_mapping=settings.severity_mapping or None,
        line_filter=line_filter,
        filename=filename,
    )
    pipeline = LogPipeline(
        log_parser,
        ContentTransform(settings.content_transforms),
        EventGrouper(settings, settings.grouping_rules or None),
        settings,
        patterns,
    )

    # Same stages as LogPipeline.process, stopping before grouping so the
    # per-event output keeps every parsed event.
    content = content[pipeline.find_entry_boundary(content):]
    events = log_parser.parse(content) if content.strip() else []
    if settings.content_transforms:
        # Transforms run on message + continuation lines and fold them together,
        # as in the original pipeline. Without transforms, the parsed events
        # are left as the parser produced them.
        pipeline.transform_events(events)

    if args.group:
        for record in _group_records(events, settings, dedup=args.dedup):
            if _meets_severity(record["severity"], args.min_severity):
                print(json.dumps(record, ensure_ascii=False), file=out)
        return 0

    if args.dedup:
        records = _dedup_records(events, settings)
    else:
        records = [_event_record(event) for event in events]
    for record in records:
        if _meets_severity(record["severity"], args.min_severity):
            print(json.dumps(record, ensure_ascii=False), file=out)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.file is None and not args.list_patterns:
        parser.error("the following arguments are required: FILE")
    try:
        return run(args)
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
