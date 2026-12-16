"""
Log parsing pipeline module.

Orchestrates the parsing stages: boundary detection → parse → transform →
group. Returns structured EventGroup objects with no dependency on any
storage layer.

This module is completely isolated from any I/O layer, making it usable
standalone for log analysis, testing, or integration into different backends.
"""

from __future__ import annotations

from datetime import datetime

from logparse.config_models import LogPatternConfig, LogSettings
from logparse.content_transform import ContentTransform
from logparse.event_grouper import EventGroup, EventGrouper
from logparse.log_parser import LogEvent, LogParser


class LogPipeline:
    """Pure parsing pipeline: parse → transform → group.

    Encapsulates the log processing stages that are independent of storage:
    1. Find the first complete log entry boundary in content
    2. Parse content into LogEvent objects via LogParser (inline LineFilter)
    3. Apply ContentTransform to each event's text (message + continuation)
    4. Group events via EventGrouper into logical units

    All dependencies are standard-library or intra-package.
    """

    def __init__(
        self,
        log_parser: LogParser,
        content_transform: ContentTransform,
        event_grouper: EventGrouper,
        settings: LogSettings | None = None,
        patterns: list[LogPatternConfig] | None = None,
    ) -> None:
        """Initialize LogPipeline with parsing components.

        Args:
            log_parser: Parser for extracting structured events from raw log text.
            content_transform: Transformer for cleaning event text before grouping.
            event_grouper: Grouper for combining related events into logical units.
            settings: Optional LogSettings (kept for callers that pass it).
            patterns: Optional list of log patterns (kept for callers that pass it).
        """
        self._parser = log_parser
        self._transform = content_transform
        self._grouper = event_grouper
        self._settings = settings
        self._patterns = patterns

    @property
    def parser(self) -> LogParser:
        """Access the underlying LogParser instance."""
        return self._parser

    def find_entry_boundary(self, content: str) -> int:
        """Find the character offset of the first complete log entry in content.

        Scans forward from the start of content until a line matches one of
        the configured patterns, ensuring we don't start mid-entry after an
        offset seek.

        Args:
            content: The raw log content to scan.

        Returns:
            Character offset of the first line that matches a configured pattern.
            Returns 0 if no match is found (process everything) or content is empty.
        """
        if not content:
            return 0

        lines = content.split("\n")
        char_offset = 0

        for line in lines:
            stripped = line.strip()
            if not stripped:
                char_offset += len(line) + 1  # +1 for the newline
                continue

            config, match = self._parser._match_line(line)
            if config is not None and match is not None:
                return char_offset

            char_offset += len(line) + 1  # +1 for the newline

        # No pattern matched any line — return 0 to process everything
        return 0

    def select_parser(self, content: str) -> LogParser:
        """Return the parser used for this content.

        Always the parser given to the constructor. Kept as a separate step
        so callers that used the original pipeline keep working.

        Args:
            content: The log content to analyze (unused).

        Returns:
            The LogParser instance given to the constructor.
        """
        return self._parser

    def transform_events(self, events: list[LogEvent]) -> list[LogEvent]:
        """Apply ContentTransform to each event's full text.

        Combines each event's message with its continuation lines, applies
        the configured transforms, and updates the event in-place.

        Args:
            events: List of LogEvent objects to transform.

        Returns:
            The same list of events (modified in-place) with transformed text.
        """
        for event in events:
            full_text = event.message
            if event.continuation_lines:
                full_text += "\n" + "\n".join(event.continuation_lines)

            transformed = self._transform.transform(full_text)

            event.message = transformed
            event.continuation_lines = []

        return events

    def process(
        self,
        content: str,
        start_offset: int = 0,
        file_date: datetime | None = None,
    ) -> list[EventGroup]:
        """Run the full parsing pipeline on raw log content.

        Executes all pure-parsing stages in sequence:
        1. Find entry boundary (skip partial entries)
        2. Select parser
        3. Parse into LogEvent objects
        4. Apply content transforms
        5. Group into EventGroups

        Args:
            content: Raw log file text.
            start_offset: Line offset for line number calculation.
            file_date: Base date for relative timestamps.

        Returns:
            List of EventGroup objects.
            Returns empty list if content is empty or produces no events.
        """
        if not content or not content.strip():
            return []

        # Step 1: Find entry boundary
        boundary_offset = self.find_entry_boundary(content)
        effective_content = content[boundary_offset:]

        if not effective_content.strip():
            return []

        # Step 2: Select parser
        parser = self.select_parser(effective_content)

        # Step 3: Parse content into LogEvent objects
        events = parser.parse(effective_content, start_offset=start_offset, file_date=file_date)

        if not events:
            return []

        # Step 4: Apply content transforms
        self.transform_events(events)

        # Step 5: Group events
        groups = self._grouper.group(events)

        return groups
