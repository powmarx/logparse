"""Tests for logparse.config_loader."""

import json

import pytest

from logparse.config_loader import ConfigError, config_from_dict, load_config


def test_loads_example_config(examples):
    config = load_config(examples / "turnstile-controller.json")
    assert [p.name for p in config.patterns] == ["turnstile_error", "turnstile_pass", "turnstile_line"]
    assert config.settings.severity_mapping["WRN"] == "warning"
    assert [r.name for r in config.settings.grouping_rules] == ["rejection_then_lock", "stall_then_close"]


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "missing.json")


def test_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{")
    with pytest.raises(ConfigError, match="not valid JSON"):
        load_config(path)


def test_unknown_key_is_rejected():
    with pytest.raises(ConfigError, match="unknown key"):
        config_from_dict({"pattern": []})


def test_duplicate_pattern_names():
    pattern = {"name": "p", "regex": "(?P<timestamp>x)", "event_type": "info"}
    with pytest.raises(ConfigError, match="duplicate"):
        config_from_dict({"patterns": [pattern, dict(pattern)]})


def test_invalid_regex_is_reported():
    with pytest.raises(ConfigError, match="invalid regex"):
        config_from_dict({"patterns": [{"name": "p", "regex": "(?P<timestamp>[", "event_type": "info"}]})


def test_pattern_without_timestamp_group():
    with pytest.raises(ConfigError, match="timestamp"):
        config_from_dict({"patterns": [{"name": "p", "regex": ".*", "event_type": "info"}]})


def test_settings_round_trip(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"settings": {"line_filters": [{"name": "f", "action": "exclude", "match": "x"}]}}))
    config = load_config(path)
    assert config.settings.line_filters[0].name == "f"
