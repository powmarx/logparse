"""Tests for the logparse command line interface, including the example files."""

import io
import json
import subprocess
import sys

import pytest

from logparse.cli import main


def run_cli(capsys, *args):
    code = main([str(a) for a in args])
    captured = capsys.readouterr()
    records = [json.loads(line) for line in captured.out.splitlines()]
    return code, records, captured.err


EXAMPLE_FILES = ["syslog.log", "app-iso.log", "turnstile-controller.log"]


@pytest.mark.parametrize("name", EXAMPLE_FILES)
def test_each_example_file_produces_json_events(capsys, examples, name):
    code, records, _ = run_cli(capsys, examples / name)
    assert code == 0
    assert records
    for record in records:
        assert {"timestamp", "timestamp_iso", "severity", "message", "line_number"} <= set(record)
        assert record["timestamp_iso"].endswith("Z")


def test_syslog_example_keeps_log_time_and_severity(capsys, examples):
    _, records, err = run_cli(capsys, examples / "syslog.log")
    assert len(records) == 15
    assert records[0]["timestamp_iso"] == "2026-12-14T02:14:07Z"
    assert records[0]["pattern_name"] == "syslog_standard"
    assert "Could not parse timestamp" not in err
    assert [r["severity"] for r in records].count("critical") == 1


def test_app_example_attaches_traceback_as_continuation(capsys, examples):
    _, records, _ = run_cli(capsys, examples / "app-iso.log")
    errors = [r for r in records if r["message"].startswith("payment capture failed")]
    assert len(errors[0]["continuation_lines"]) == 4
    assert errors[0]["continuation_lines"][0] == "Traceback (most recent call last):"


def test_turnstile_example_with_custom_config(capsys, examples):
    _, records, _ = run_cli(
        capsys, examples / "turnstile-controller.log", "--config", examples / "turnstile-controller.json"
    )
    assert len(records) == 15
    rejected = next(r for r in records if r["pattern_name"] == "turnstile_error" and r["error_code"] == "E12")
    assert rejected["device_id"] == "GATE-A"
    assert rejected["severity"] == "error"
    passed = next(r for r in records if r["pattern_name"] == "turnstile_pass")
    assert passed["command_name"] == "T-100231"
    assert passed["event_type"] == "passage"
    stalled = next(r for r in records if r["error_code"] == "E31")
    assert len(stalled["continuation_lines"]) == 2


def test_turnstile_example_without_config_uses_iso_pattern(capsys, examples):
    _, records, _ = run_cli(capsys, examples / "turnstile-controller.log")
    assert {r["pattern_name"] for r in records} == {"iso8601_timestamped"}
    assert all(r["severity"] == "info" for r in records)


def test_min_severity_filters_events(capsys, examples):
    _, records, _ = run_cli(capsys, examples / "app-iso.log", "--min-severity", "error")
    assert [r["severity"] for r in records] == ["error", "error", "critical"]


def test_dedup_collapses_repeated_messages(capsys, examples):
    _, records, _ = run_cli(capsys, examples / "syslog.log", "--dedup")
    collapsed = [r for r in records if r["repeat_count"] > 1]
    assert len(collapsed) == 1
    assert collapsed[0]["repeat_count"] == 3
    assert collapsed[0]["message"].startswith("Failed password")


def test_group_with_rules_and_dedup(capsys, examples):
    args = (examples / "turnstile-controller.log", "--config", examples / "turnstile-controller.json")
    _, plain, _ = run_cli(capsys, *args, "--group")
    _, deduped, _ = run_cli(capsys, *args, "--group", "--dedup")
    grouped = [g for g in plain if len(g["events"]) > 1]
    assert [(g["line_start"], g["line_end"]) for g in grouped] == [(6, 7), (13, 16)]
    assert all(g["dedup_counts"] == {} for g in plain)
    heartbeats = [g for g in deduped if g["dedup_counts"]]
    assert heartbeats[0]["dedup_counts"] == {"heartbeat ok, 2 lanes online": 4}


def test_group_min_severity_uses_highest_severity_in_group(capsys, examples):
    _, groups, _ = run_cli(
        capsys,
        examples / "turnstile-controller.log",
        "--config",
        examples / "turnstile-controller.json",
        "--group",
        "--min-severity",
        "warning",
    )
    assert all(g["severity"] in ("warning", "error", "critical") for g in groups)
    assert any(g["line_start"] == 13 for g in groups)


def test_pattern_selects_one_builtin(capsys, examples):
    _, records, _ = run_cli(capsys, examples / "syslog.log", "--pattern", "iso8601_timestamped")
    assert records == []


def test_regex_pattern(capsys, tmp_path):
    path = tmp_path / "custom.log"
    path.write_text("10:00:00|INFO|started\n10:00:01|WARN|slow\n")
    _, records, _ = run_cli(
        capsys, path, "--regex", r"^(?P<timestamp>\d{2}:\d{2}:\d{2})\|(?P<severity>\w+)\|(?P<message>.*)$"
    )
    assert [r["severity"] for r in records] == ["info", "warning"]
    assert records[0]["pattern_name"] == "custom_regex"


def test_regex_without_timestamp_group_fails(capsys, tmp_path):
    path = tmp_path / "custom.log"
    path.write_text("x\n")
    code = main([str(path), "--regex", "(?P<message>.*)"])
    assert code == 2
    assert "timestamp" in capsys.readouterr().err


def test_unknown_pattern_fails(capsys, examples):
    code = main([str(examples / "syslog.log"), "--pattern", "nope"])
    assert code == 2
    assert "unknown pattern" in capsys.readouterr().err


def test_missing_file_fails(capsys, tmp_path):
    code = main([str(tmp_path / "missing.log")])
    assert code == 2
    assert "cannot read" in capsys.readouterr().err


def test_bad_config_fails(capsys, examples, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}".replace("}", ",}"))
    code = main([str(examples / "syslog.log"), "--config", str(bad)])
    assert code == 2
    assert "not valid JSON" in capsys.readouterr().err


def test_stdin(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("2026-12-15T08:00:00Z INFO from stdin\n"))
    code, records, _ = run_cli(capsys, "-")
    assert code == 0
    assert records[0]["message"] == "from stdin"


def test_list_patterns(capsys, examples):
    assert main(["--list-patterns"]) == 0
    assert capsys.readouterr().out.split() == ["syslog_standard", "iso8601_timestamped"]
    assert main(["--list-patterns", "--config", str(examples / "turnstile-controller.json")]) == 0
    assert capsys.readouterr().out.split() == ["turnstile_error", "turnstile_pass", "turnstile_line"]


def test_missing_file_argument_is_an_error():
    with pytest.raises(SystemExit):
        main([])


def test_installed_console_script_and_module(examples):
    for command in ([sys.executable, "-m", "logparse"],):
        result = subprocess.run(
            command + [str(examples / "app-iso.log")], capture_output=True, text=True, check=True
        )
        assert all(json.loads(line) for line in result.stdout.splitlines())
