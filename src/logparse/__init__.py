__version__ = "0.1.0"

"""Log parsing package.

This package contains the complete log parsing pipeline that can be used
standalone, with no storage or I/O layer:

- config_models: Dataclass configuration schema for patterns, filters, settings
- severity: Severity normalization mapping
- line_filter: Include/exclude filtering of raw log lines
- log_parser: Pattern-based parsing of raw text into LogEvent objects
- content_transform: Text transformation rules (extract, replace, strip, collapse)
- event_grouper: Grouping related events into logical units
- log_pipeline: Orchestrator that chains all stages together

Usage:
    from logparse import LogPipeline, LogParser, LogSettings

    pipeline = LogPipeline(
        LogParser(),
        ContentTransform([]),
        EventGrouper(LogSettings()),
    )
    groups = pipeline.process(raw_log_content)
"""

from logparse.config_models import (
    ContentTransformConfig,
    GroupingRuleConfig,
    LineFilterConfig,
    LogPatternConfig,
    LogSettings,
)
from logparse.content_transform import ContentTransform
from logparse.event_grouper import EventGroup, EventGrouper
from logparse.line_filter import FilterResult, LineFilter
from logparse.log_parser import LogEvent, LogParser
from logparse.log_pipeline import LogPipeline
from logparse.severity import DEFAULT_SEVERITY_MAP, normalize_severity

__all__ = [
    "ContentTransform",
    "ContentTransformConfig",
    "DEFAULT_SEVERITY_MAP",
    "EventGroup",
    "EventGrouper",
    "FilterResult",
    "GroupingRuleConfig",
    "LineFilter",
    "LineFilterConfig",
    "LogEvent",
    "LogParser",
    "LogPatternConfig",
    "LogPipeline",
    "LogSettings",
    "normalize_severity",
]
