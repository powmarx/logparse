"""Tests for logparse.content_transform."""

from logparse.config_models import ContentTransformConfig
from logparse.content_transform import ContentTransform


def test_no_transforms_returns_text_unchanged():
    assert ContentTransform([]).transform("abc") == "abc"


def test_replace_supports_backreferences():
    t = ContentTransform([ContentTransformConfig(
        name="mask_ticket", match=r"ticket=T-(\d+)", action="replace", replacement=r"ticket=<\1>"
    )])
    assert t.transform("PASS ticket=T-100231 in") == "PASS ticket=<100231> in"


def test_strip_removes_match():
    t = ContentTransform([ContentTransformConfig(name="strip_thread", match=r"\[thread-\d+\] ", action="strip")])
    assert t.transform("[thread-7] started") == "started"


def test_extract_keeps_named_fields():
    t = ContentTransform([ContentTransformConfig(
        name="extract", match=r"user=(?P<user>\w+) action=(?P<action>\w+)", action="extract", fields=["user", "action"]
    )])
    assert t.transform("ts user=deploy action=login extra=1") == "deploy login"


def test_collapse_truncates_long_match():
    t = ContentTransform([ContentTransformConfig(
        name="collapse", match=r"payload=\S+", action="collapse", max_length=10,
        annotation_template="...[{byte_count} removed]",
    )])
    assert t.transform("payload=" + "x" * 20) == "payload=xx...[18 removed]"


def test_collapse_leaves_short_match():
    t = ContentTransform([ContentTransformConfig(name="collapse", match=r"payload=\S+", action="collapse", max_length=50)])
    assert t.transform("payload=abc") == "payload=abc"


def test_transforms_apply_in_priority_order():
    t = ContentTransform([
        ContentTransformConfig(name="second", match=r"b", action="replace", replacement="c", priority=20),
        ContentTransformConfig(name="first", match=r"a", action="replace", replacement="b", priority=10),
    ])
    assert t.transform("a") == "c"
