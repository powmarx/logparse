"""Tests for logparse.log_pipeline."""

from logparse.config_models import ContentTransformConfig, LogSettings
from logparse.content_transform import ContentTransform
from logparse.event_grouper import EventGrouper
from logparse.log_parser import LogParser
from logparse.log_pipeline import LogPipeline


def make_pipeline(settings=None, transforms=()):
    settings = settings or LogSettings()
    return LogPipeline(
        LogParser(settings=settings),
        ContentTransform(list(transforms)),
        EventGrouper(settings),
        settings,
        None,
    )


def test_process_with_settings_does_not_fail():
    groups = make_pipeline().process("2026-12-15T08:00:00Z INFO hello\n")
    assert [g.text for g in groups] == ["hello"]


def test_process_empty_content():
    assert make_pipeline().process("") == []
    assert make_pipeline().process("   \n") == []


def test_leading_partial_entry_is_skipped():
    content = "    leftover continuation\n2026-12-15T08:00:00Z INFO hello\n"
    pipeline = make_pipeline()
    assert pipeline.find_entry_boundary(content) == len("    leftover continuation\n")
    assert [g.text for g in pipeline.process(content)] == ["hello"]


def test_transforms_fold_continuation_lines_into_message():
    transforms = [ContentTransformConfig(name="strip_prefix", match=r"detail: ", action="strip")]
    content = "2026-12-15T08:00:00Z ERROR boom\ndetail: one\n"
    groups = make_pipeline(transforms=transforms).process(content)
    assert groups[0].text == "boom\none"
    assert groups[0].events[0].continuation_lines == []
