"""Loading of JSON pattern configuration files.

A configuration file describes how to parse one log format:

.. code-block:: json

    {
      "patterns": [
        {"name": "app_line", "regex": "(?P<timestamp>...)", "event_type": "info"}
      ],
      "settings": {
        "line_filters": [...],
        "content_transforms": [...],
        "grouping_rules": [...]
      }
    }

``patterns`` lists the log patterns (see LogPatternConfig). ``settings`` is
optional and maps to the LogSettings fields. Unknown keys are rejected so
that typos are reported instead of silently ignored.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from logparse.config_models import (
    ContentTransformConfig,
    GroupingRuleConfig,
    LineFilterConfig,
    LogPatternConfig,
    LogSettings,
)


class ConfigError(ValueError):
    """Raised when a configuration file cannot be read or is invalid."""


@dataclass
class PatternConfig:
    """Patterns and settings loaded from a configuration file."""

    patterns: list[LogPatternConfig] = field(default_factory=list)
    settings: LogSettings = field(default_factory=LogSettings)


def _check_keys(data: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(
            f"{where}: unknown key(s) {unknown}; allowed keys are {sorted(allowed)}"
        )


def _build(cls: type, data: Any, where: str) -> Any:
    if not isinstance(data, dict):
        raise ConfigError(f"{where}: expected an object, got {type(data).__name__}")
    allowed = {f.name for f in fields(cls)}
    _check_keys(data, allowed, where)
    try:
        obj = cls(**data)
    except TypeError as exc:
        raise ConfigError(f"{where}: {exc}") from exc
    except ValueError as exc:
        raise ConfigError(f"{where}: {exc}") from exc
    return obj


def _build_list(cls: type, items: Any, where: str) -> list[Any]:
    if not isinstance(items, list):
        raise ConfigError(f"{where}: expected a list, got {type(items).__name__}")
    return [_build(cls, item, f"{where}[{i}]") for i, item in enumerate(items)]


def _check_regex(pattern: str, where: str) -> None:
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ConfigError(f"{where}: invalid regex: {exc}") from exc


def config_from_dict(data: Any, source: str = "<config>") -> PatternConfig:
    """Build a PatternConfig from an already parsed JSON object."""
    if not isinstance(data, dict):
        raise ConfigError(f"{source}: expected a JSON object at the top level")
    _check_keys(data, {"patterns", "settings"}, source)

    patterns = _build_list(LogPatternConfig, data.get("patterns", []), f"{source}: patterns")
    names: set[str] = set()
    for i, pattern in enumerate(patterns):
        if pattern.name in names:
            raise ConfigError(f"{source}: patterns[{i}]: duplicate name '{pattern.name}'")
        names.add(pattern.name)
        _check_regex(pattern.regex, f"{source}: patterns[{i}] (name='{pattern.name}')")

    raw_settings = data.get("settings", {})
    if not isinstance(raw_settings, dict):
        raise ConfigError(f"{source}: settings: expected an object")
    settings_fields = {f.name for f in fields(LogSettings)}
    _check_keys(raw_settings, settings_fields, f"{source}: settings")

    kwargs: dict[str, Any] = {}
    for key, value in raw_settings.items():
        if key == "line_filters":
            value = _build_list(LineFilterConfig, value, f"{source}: settings.line_filters")
            for i, flt in enumerate(value):
                _check_regex(flt.match, f"{source}: settings.line_filters[{i}]")
        elif key == "content_transforms":
            value = _build_list(
                ContentTransformConfig, value, f"{source}: settings.content_transforms"
            )
            for i, tr in enumerate(value):
                _check_regex(tr.match, f"{source}: settings.content_transforms[{i}]")
        elif key == "grouping_rules":
            value = _build_list(GroupingRuleConfig, value, f"{source}: settings.grouping_rules")
            for i, rule in enumerate(value):
                _check_regex(rule.start_pattern, f"{source}: settings.grouping_rules[{i}]")
                for j, cont in enumerate(rule.continuation_patterns):
                    _check_regex(
                        cont,
                        f"{source}: settings.grouping_rules[{i}].continuation_patterns[{j}]",
                    )
        kwargs[key] = value

    try:
        settings = LogSettings(**kwargs)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{source}: settings: {exc}") from exc

    return PatternConfig(patterns=patterns, settings=settings)


def load_config(path: str | Path) -> PatternConfig:
    """Read and validate a JSON pattern configuration file."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config '{path}': {exc.strerror}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config '{path}' is not valid JSON: {exc}") from exc
    return config_from_dict(data, source=str(path))
