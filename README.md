# logparse

`logparse` is a pattern-based log parser in Python. It reads a log file, matches
each line against regular expressions with named groups, and turns the lines
into structured events with a normalized timestamp, a severity, a message and
optional fields. Lines that match no pattern are attached to the event above
them as continuation lines, so multi-line entries such as tracebacks stay
together. It can also filter lines, transform event text, group related events
and collapse runs of repeated messages.

The parser, line filter, content transforms, severity mapping, event grouping
and deduplication come from the log parsing code I wrote for one of my own tools. This
repository holds them as a standalone package with a command line interface.
It has no runtime dependencies.

## What it does

- **Patterns.** Built-in patterns for BSD syslog (`Dec 14 02:14:07 host app: message`)
  and ISO 8601 timestamps (`2026-12-15T08:00:00.112Z INFO message`). Custom
  formats are defined in a JSON configuration file.
- **Timestamps.** ISO 8601 with or without a timezone, `YYYY-MM-DD HH:MM:SS`,
  epoch seconds or milliseconds, relative `HH:MM:SS:mmm` times combined with a
  date taken from a `name-YY-MM-DD.log` file name, and BSD syslog times. All are
  normalized to UTC ISO 8601.
- **Severity.** Raw levels such as `ERR`, `WRN`, `DBG`, `WARNING` or `FATAL` are
  normalized to `debug`, `info`, `warning`, `error` or `critical`.
- **Line filters.** Include or exclude rules evaluated before parsing.
- **Content transforms.** `extract`, `replace`, `strip` and `collapse` rules
  applied to event text.
- **Grouping and dedup.** Grouping rules join a start event with the following
  events inside a time window. Runs of consecutive identical messages are
  collapsed once they reach `dedup_threshold` (3 by default).

## Install

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
```

For development, install the test dependency too:

```bash
pip install -e '.[dev]'
```

## Command line usage

```
logparse FILE [--pattern NAME | --regex REGEX] [--config FILE]
              [--group] [--dedup] [--min-severity LEVEL] [--list-patterns]
```

`FILE` can be `-` to read from standard input. Each event is printed as one
JSON object per line.

| Option | Meaning |
|---|---|
| `--pattern NAME` | Use only the pattern with this name, built-in or from `--config`. |
| `--regex REGEX` | Use this regular expression. It must contain a `(?P<timestamp>...)` group. |
| `--config FILE` | JSON file with `patterns` and optional `settings`. |
| `--group` | Print event groups instead of single events, using the grouping rules from `--config`. |
| `--dedup` | Collapse runs of consecutive identical messages. Adds `repeat_count` to events, or `dedup_counts` to groups. |
| `--min-severity LEVEL` | Keep only events, or groups, at this level or higher: `debug`, `info`, `warning`, `error`, `critical`. |
| `--list-patterns` | List the pattern names that would be used and exit. |

### Examples

The `examples/` folder has three made-up log files: a syslog file, an ISO
timestamped application log, and a log from a fictional turnstile controller.

Syslog:

```console
$ logparse examples/syslog.log
{"timestamp": "Dec 14 02:14:07", "timestamp_iso": "2026-12-14T02:14:07Z", "severity_raw": "", "severity": "info", "message": "Started Nightly backup timer.", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 1, "continuation_lines": [], "pattern_name": "syslog_standard"}
{"timestamp": "Dec 14 02:14:07", "timestamp_iso": "2026-12-14T02:14:07Z", "severity_raw": "INFO", "severity": "info", "message": "backup job started for volume /srv/data", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 2, "continuation_lines": [], "pattern_name": "syslog_standard"}
...
```

The three identical failed login lines are collapsed with `--dedup`:

```console
$ logparse examples/syslog.log --dedup
...
{"timestamp": "Dec 14 06:40:55", "timestamp_iso": "2026-12-14T06:40:55Z", "severity_raw": "", "severity": "info", "message": "Failed password for invalid user admin from 198.51.100.23 port 40311 ssh2", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 9, "continuation_lines": [], "pattern_name": "syslog_standard", "repeat_count": 3}
...
```

ISO timestamped application log. The traceback lines are attached to the error
event above them:

```console
$ logparse examples/app-iso.log
...
{"timestamp": "2026-12-15T08:01:44.208Z", "timestamp_iso": "2026-12-15T08:01:44Z", "severity_raw": "ERROR", "severity": "error", "message": "payment capture failed order_id=ord_7f3c", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 8, "continuation_lines": ["Traceback (most recent call last):", "  File \"orders/payments.py\", line 88, in capture", "    raise PaymentGatewayTimeout(\"gateway did not respond in 5 s\")", "PaymentGatewayTimeout: gateway did not respond in 5 s"], "pattern_name": "iso8601_timestamped"}
...
```

```console
$ logparse examples/app-iso.log --min-severity warning
{"timestamp": "2026-12-15T08:00:09.350Z", "timestamp_iso": "2026-12-15T08:00:09Z", "severity_raw": "WARN", "severity": "warning", "message": "POST /api/orders 409 12ms order_id=ord_7f3b duplicate idempotency key", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 6, "continuation_lines": [], "pattern_name": "iso8601_timestamped"}
{"timestamp": "2026-12-15T08:01:44.208Z", "timestamp_iso": "2026-12-15T08:01:44Z", "severity_raw": "ERROR", "severity": "error", "message": "payment capture failed order_id=ord_7f3c", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 8, "continuation_lines": ["Traceback (most recent call last):", "  File \"orders/payments.py\", line 88, in capture", "    raise PaymentGatewayTimeout(\"gateway did not respond in 5 s\")", "PaymentGatewayTimeout: gateway did not respond in 5 s"], "pattern_name": "iso8601_timestamped"}
{"timestamp": "2026-12-15T08:01:49.775Z", "timestamp_iso": "2026-12-15T08:01:49Z", "severity_raw": "ERROR", "severity": "error", "message": "payment capture failed order_id=ord_7f3c attempt=2", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 14, "continuation_lines": [], "pattern_name": "iso8601_timestamped"}
{"timestamp": "2026-12-15T08:01:49.776Z", "timestamp_iso": "2026-12-15T08:01:49Z", "severity_raw": "CRITICAL", "severity": "critical", "message": "order ord_7f3c moved to manual review", "device_id": "", "command_name": "", "error_code": "", "event_type": "info", "line_number": 15, "continuation_lines": [], "pattern_name": "iso8601_timestamped"}
```

Turnstile controller log with its custom pattern configuration:

```console
$ logparse examples/turnstile-controller.log --config examples/turnstile-controller.json
{"timestamp": "2026-12-15 07:30:00.000", "timestamp_iso": "2026-12-15T07:30:00Z", "severity_raw": "INF", "severity": "info", "message": "controller started, firmware 3.2.0", "device_id": "CTRL-01", "command_name": "", "error_code": "", "event_type": "info", "line_number": 1, "continuation_lines": [], "pattern_name": "turnstile_line"}
{"timestamp": "2026-12-15 07:30:04.118", "timestamp_iso": "2026-12-15T07:30:04Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100231 direction=in", "device_id": "GATE-A", "command_name": "T-100231", "error_code": "", "event_type": "passage", "line_number": 3, "continuation_lines": [], "pattern_name": "turnstile_pass"}
{"timestamp": "2026-12-15 07:30:42.390", "timestamp_iso": "2026-12-15T07:30:42Z", "severity_raw": "ERR", "severity": "error", "message": "motor stalled code=E31 reason=obstruction", "device_id": "GATE-B", "command_name": "", "error_code": "E31", "event_type": "error", "line_number": 13, "continuation_lines": ["    sensor state: entry=blocked exit=clear", "    motor current: 4.8 A (limit 3.5 A)"], "pattern_name": "turnstile_error"}
...
```

Grouped, with repeated heartbeats collapsed:

```console
$ logparse examples/turnstile-controller.log --config examples/turnstile-controller.json --group --dedup
...
{"line_start": 1, "line_end": 1, "timestamp_start": "2026-12-15T07:30:00Z", "timestamp_end": "2026-12-15T07:30:00Z", "severity": "info", "event_type": "info", "device_id": "CTRL-01", "error_code": "", "dedup_counts": {}, "text": "controller started, firmware 3.2.0", "events": [{"timestamp": "2026-12-15 07:30:00.000", "timestamp_iso": "2026-12-15T07:30:00Z", "severity_raw": "INF", "severity": "info", "message": "controller started, firmware 3.2.0", "device_id": "CTRL-01", "command_name": "", "error_code": "", "event_type": "info", "line_number": 1, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 2, "line_end": 2, "timestamp_start": "2026-12-15T07:30:00Z", "timestamp_end": "2026-12-15T07:30:00Z", "severity": "info", "event_type": "info", "device_id": "GATE-A", "error_code": "", "dedup_counts": {}, "text": "lane opened for entry", "events": [{"timestamp": "2026-12-15 07:30:00.412", "timestamp_iso": "2026-12-15T07:30:00Z", "severity_raw": "INF", "severity": "info", "message": "lane opened for entry", "device_id": "GATE-A", "command_name": "", "error_code": "", "event_type": "info", "line_number": 2, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 3, "line_end": 3, "timestamp_start": "2026-12-15T07:30:04Z", "timestamp_end": "2026-12-15T07:30:04Z", "severity": "info", "event_type": "passage", "device_id": "GATE-A", "error_code": "", "dedup_counts": {}, "text": "PASS ticket=T-100231 direction=in", "events": [{"timestamp": "2026-12-15 07:30:04.118", "timestamp_iso": "2026-12-15T07:30:04Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100231 direction=in", "device_id": "GATE-A", "command_name": "T-100231", "error_code": "", "event_type": "passage", "line_number": 3, "continuation_lines": [], "pattern_name": "turnstile_pass"}]}
{"line_start": 4, "line_end": 4, "timestamp_start": "2026-12-15T07:30:06Z", "timestamp_end": "2026-12-15T07:30:06Z", "severity": "info", "event_type": "passage", "device_id": "GATE-B", "error_code": "", "dedup_counts": {}, "text": "PASS ticket=T-100232 direction=in", "events": [{"timestamp": "2026-12-15 07:30:06.903", "timestamp_iso": "2026-12-15T07:30:06Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100232 direction=in", "device_id": "GATE-B", "command_name": "T-100232", "error_code": "", "event_type": "passage", "line_number": 4, "continuation_lines": [], "pattern_name": "turnstile_pass"}]}
{"line_start": 5, "line_end": 5, "timestamp_start": "2026-12-15T07:30:09Z", "timestamp_end": "2026-12-15T07:30:09Z", "severity": "warning", "event_type": "info", "device_id": "GATE-B", "error_code": "", "dedup_counts": {}, "text": "ticket T-100232 read slowly, retry 1", "events": [{"timestamp": "2026-12-15 07:30:09.551", "timestamp_iso": "2026-12-15T07:30:09Z", "severity_raw": "WRN", "severity": "warning", "message": "ticket T-100232 read slowly, retry 1", "device_id": "GATE-B", "command_name": "", "error_code": "", "event_type": "info", "line_number": 5, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 6, "line_end": 7, "timestamp_start": "2026-12-15T07:30:15Z", "timestamp_end": "2026-12-15T07:30:15Z", "severity": "error", "event_type": "error", "device_id": "GATE-A", "error_code": "E12", "dedup_counts": {}, "text": "ticket rejected code=E12 reason=expired ticket=T-099874\ngate locked after rejection", "events": [{"timestamp": "2026-12-15 07:30:15.020", "timestamp_iso": "2026-12-15T07:30:15Z", "severity_raw": "ERR", "severity": "error", "message": "ticket rejected code=E12 reason=expired ticket=T-099874", "device_id": "GATE-A", "command_name": "", "error_code": "E12", "event_type": "error", "line_number": 6, "continuation_lines": [], "pattern_name": "turnstile_error"}, {"timestamp": "2026-12-15 07:30:15.300", "timestamp_iso": "2026-12-15T07:30:15Z", "severity_raw": "INF", "severity": "info", "message": "gate locked after rejection", "device_id": "GATE-A", "command_name": "", "error_code": "", "event_type": "info", "line_number": 7, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 8, "line_end": 8, "timestamp_start": "2026-12-15T07:30:21Z", "timestamp_end": "2026-12-15T07:30:21Z", "severity": "info", "event_type": "passage", "device_id": "GATE-A", "error_code": "", "dedup_counts": {}, "text": "PASS ticket=T-100233 direction=in", "events": [{"timestamp": "2026-12-15 07:30:21.744", "timestamp_iso": "2026-12-15T07:30:21Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100233 direction=in", "device_id": "GATE-A", "command_name": "T-100233", "error_code": "", "event_type": "passage", "line_number": 8, "continuation_lines": [], "pattern_name": "turnstile_pass"}]}
{"line_start": 9, "line_end": 9, "timestamp_start": "2026-12-15T07:30:30Z", "timestamp_end": "2026-12-15T07:30:30Z", "severity": "debug", "event_type": "info", "device_id": "CTRL-01", "error_code": "", "dedup_counts": {"heartbeat ok, 2 lanes online": 4}, "text": "heartbeat ok, 2 lanes online [repeated 4x]", "events": [{"timestamp": "2026-12-15 07:30:30.000", "timestamp_iso": "2026-12-15T07:30:30Z", "severity_raw": "DBG", "severity": "debug", "message": "heartbeat ok, 2 lanes online", "device_id": "CTRL-01", "command_name": "", "error_code": "", "event_type": "info", "line_number": 9, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 13, "line_end": 16, "timestamp_start": "2026-12-15T07:30:42Z", "timestamp_end": "2026-12-15T07:30:43Z", "severity": "error", "event_type": "error", "device_id": "GATE-B", "error_code": "E31", "dedup_counts": {}, "text": "motor stalled code=E31 reason=obstruction\n    sensor state: entry=blocked exit=clear\n    motor current: 4.8 A (limit 3.5 A)\nlane closed for maintenance", "events": [{"timestamp": "2026-12-15 07:30:42.390", "timestamp_iso": "2026-12-15T07:30:42Z", "severity_raw": "ERR", "severity": "error", "message": "motor stalled code=E31 reason=obstruction", "device_id": "GATE-B", "command_name": "", "error_code": "E31", "event_type": "error", "line_number": 13, "continuation_lines": ["    sensor state: entry=blocked exit=clear", "    motor current: 4.8 A (limit 3.5 A)"], "pattern_name": "turnstile_error"}, {"timestamp": "2026-12-15 07:30:43.010", "timestamp_iso": "2026-12-15T07:30:43Z", "severity_raw": "WRN", "severity": "warning", "message": "lane closed for maintenance", "device_id": "GATE-B", "command_name": "", "error_code": "", "event_type": "info", "line_number": 16, "continuation_lines": [], "pattern_name": "turnstile_line"}]}
{"line_start": 17, "line_end": 17, "timestamp_start": "2026-12-15T07:31:02Z", "timestamp_end": "2026-12-15T07:31:02Z", "severity": "info", "event_type": "passage", "device_id": "GATE-A", "error_code": "", "dedup_counts": {}, "text": "PASS ticket=T-100234 direction=out", "events": [{"timestamp": "2026-12-15 07:31:02.655", "timestamp_iso": "2026-12-15T07:31:02Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100234 direction=out", "device_id": "GATE-A", "command_name": "T-100234", "error_code": "", "event_type": "passage", "line_number": 17, "continuation_lines": [], "pattern_name": "turnstile_pass"}]}
{"line_start": 17, "line_end": 17, "timestamp_start": "2026-12-15T07:31:02Z", "timestamp_end": "2026-12-15T07:31:02Z", "severity": "info", "event_type": "passage", "device_id": "GATE-A", "error_code": "", "dedup_counts": {}, "text": "PASS ticket=T-100234 direction=out", "events": [{"timestamp": "2026-12-15 07:31:02.655", "timestamp_iso": "2026-12-15T07:31:02Z", "severity_raw": "INF", "severity": "info", "message": "PASS ticket=T-100234 direction=out", "device_id": "GATE-A", "command_name": "T-100234", "error_code": "", "event_type": "passage", "line_number": 17, "continuation_lines": [], "pattern_name": "turnstile_pass"}]}
```

Without the configuration, the same file is read with the built-in ISO pattern,
which leaves the `| INF | GATE-A |` part inside the message and reports every
severity as `info`.

## Custom patterns

A configuration file is a JSON object with a `patterns` list and an optional
`settings` object. `examples/turnstile-controller.json` is a complete example:

```json
{
  "patterns": [
    {
      "name": "turnstile_error",
      "regex": "^(?P<timestamp>\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}\\.\\d{3}) \\| (?P<severity>[A-Z]{3}) \\| (?P<device_id>[\\w-]+) \\| (?P<message>.*\\bcode=(?P<error_code>[A-Z]\\d+)\\b.*)$",
      "event_type": "error",
      "priority": 100
    }
  ],
  "settings": {
    "severity_mapping": {
      "INF": "info",
      "WRN": "warning",
      "ERR": "error",
      "DBG": "debug"
    },
    "grouping_rules": [
      {
        "name": "rejection_then_lock",
        "start_pattern": "ticket rejected",
        "continuation_patterns": [
          "gate locked"
        ],
        "time_window_ms": 2000
      }
    ]
  }
}
```

Each pattern has:

- `name`: letters, digits and underscores, unique in the file.
- `regex`: a Python regular expression. It must contain a `(?P<timestamp>...)`
  group. Optional groups are `severity`, `message`, `device_id`,
  `command_name` and `error_code`.
- `event_type`: a label stored on each event the pattern matches, such as
  `info`, `error` or `passage`.
- `priority`: 1 to 999, default 500. Patterns are tried from the lowest number
  to the highest, so specific patterns should have lower numbers than a
  catch-all.

`settings` accepts the parser settings:

| Key | Default | Meaning |
|---|---|---|
| `severity_mapping` | `{}` | Extra or overriding raw level to normalized level entries. |
| `severity_types` | `[]` | If set, a line whose text before the first `:` is not in this list is treated as a continuation line. |
| `line_filters` | `[]` | `{"name", "action": "include" or "exclude", "match", "priority"}` rules. |
| `default_filter_action` | `"include"` | Action for lines that match no filter. |
| `content_transforms` | `[]` | `{"name", "match", "action", "priority", ...}` rules with action `extract`, `replace`, `strip` or `collapse`. |
| `grouping_rules` | `[]` | `{"name", "start_pattern", "continuation_patterns", "time_window_ms"}` rules used by `--group`. |
| `group_time_window_ms` | `500` | Default time window for grouping rules. |
| `max_group_lines` | `500` | Maximum events in one group. |
| `max_continuation_lines` | `500` | Maximum continuation lines per event. |
| `dedup_threshold` | `3` | Minimum run length that `--dedup` collapses. |

Unknown keys and invalid regular expressions are reported as errors.

## Using it as a library

```python
from logparse import ContentTransform, EventGrouper, LogParser, LogPipeline, LogSettings

settings = LogSettings()
pipeline = LogPipeline(LogParser(), ContentTransform([]), EventGrouper(settings))
for group in pipeline.process(open("examples/app-iso.log").read()):
    print(group.timestamp_start, group.severity, group.text)
```

## Tests

```bash
pip install -e '.[dev]'
pytest
```

The tests cover the parser, timestamps, filters, transforms, severity mapping,
grouping, the configuration loader, and the command line on every file in
`examples/`.

## License

Apache License 2.0. See [LICENSE](LICENSE).
