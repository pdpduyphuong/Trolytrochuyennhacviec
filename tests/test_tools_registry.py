"""Test registry công cụ."""

from __future__ import annotations

import pytest

from xiaozhi.tools.registry import ToolError, ToolRegistry, schema_object


def make_registry():
    reg = ToolRegistry()
    reg.register(
        "echo",
        "Trả lại tham số",
        schema_object({"text": {"type": "string"}}),
        handler=lambda args: f"echo:{args['text']}",
    )
    return reg


def test_register_and_specs():
    reg = make_registry()
    assert reg.names() == ["echo"]
    spec = reg.specs()[0]
    assert spec.name == "echo"
    assert spec.to_openai()["function"]["parameters"]["type"] == "object"


def test_execute_ok():
    reg = make_registry()
    assert reg.execute("echo", {"text": "xin"}) == "echo:xin"


def test_execute_unknown_tool():
    reg = make_registry()
    with pytest.raises(ToolError) as exc:
        reg.execute("khong_ton_tai", {})
    assert "khong_ton_tai" in str(exc.value)


def test_execute_missing_required_param():
    reg = make_registry()
    with pytest.raises(ToolError) as exc:
        reg.execute("echo", {})
    assert "thiếu tham số" in str(exc.value)


def test_execute_non_dict_args():
    reg = make_registry()
    with pytest.raises(ToolError):
        reg.execute("echo", ["không", "phải", "object"])  # type: ignore[arg-type]


def test_duplicate_name_rejected():
    reg = make_registry()
    with pytest.raises(ValueError):
        reg.register("echo", "trùng", schema_object({}), handler=lambda a: "x")


def test_non_string_result_serialized():
    reg = ToolRegistry()
    reg.register("num", "trả số", schema_object({}, required=[]), handler=lambda a: 42, required=())
    assert reg.execute("num", {}) == "42"


def test_default_registry_has_all_tools():
    from xiaozhi.tools import build_default_registry

    reg = build_default_registry(dry_run=True)
    names = set(reg.names())
    assert {"open_url", "open_app", "get_time", "get_date",
            "add_reminder", "list_reminders", "cancel_reminder"} <= names
