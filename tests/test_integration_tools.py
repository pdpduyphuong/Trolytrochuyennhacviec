"""Tích hợp: Assistant thật (mock LLM) + registry công cụ thật."""

from __future__ import annotations

import pytest

from xiaozhi.config import MODE_ONLINE, AppConfig
from xiaozhi.core.assistant import Assistant
from xiaozhi.llm.mock_client import MockLLMClient
from xiaozhi.llm.router import LLMRouter
from xiaozhi.storage import db
from xiaozhi.tools import build_default_registry


@pytest.fixture
def session(tmp_path):
    config = AppConfig.load(tmp_path / "config.json")
    config.mode = MODE_ONLINE
    config.online_provider = "mock"
    conn = db.connect(tmp_path / "history.db")
    registry = build_default_registry(config, conn, dry_run=True)
    router = LLMRouter(config, factory=lambda name: MockLLMClient())
    return Assistant(config, router, registry, conn), conn


def test_mock_llm_creates_reminder_via_tool(session):
    asst, conn = session
    result = asst.ask("nhắc việc 10 phút nữa họp nhóm")

    assert result.error == ""
    assert result.tool_events[0].name == "add_reminder"
    assert result.tool_events[0].ok is True
    rows = db.list_reminders(conn)
    assert len(rows) == 1 and "họp nhóm" in rows[0]["text"]
    assert "Đã đặt nhắc việc" in result.text


def test_mock_llm_opens_url_dry_run(session):
    asst, conn = session
    result = asst.ask("mở google.com giúp mình")

    assert result.error == ""
    ev = result.tool_events[0]
    assert ev.name == "open_url" and ev.ok
    assert "google.com" in str(ev.arguments)
    # lịch sử đã lưu 2 lượt user/assistant
    assert [m["role"] for m in db.load_history(conn)][-2:] == ["user", "assistant"]


def test_get_time_tool_real(session):
    asst, conn = session
    # mock không phát hiện tool -> gọi trực tiếp registry để kiểm tra tool thật
    registry = build_default_registry(conn=conn, dry_run=True)
    out = registry.execute("get_time", {})
    assert out.startswith("Bây giờ là")
