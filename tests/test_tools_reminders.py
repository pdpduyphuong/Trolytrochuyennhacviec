"""Test nhắc việc: tool + ReminderService + notifier."""

from __future__ import annotations

import pytest

from xiaozhi.adapters import notifier
from xiaozhi.storage import db
from xiaozhi.tools import build_default_registry
from xiaozhi.tools.registry import ToolError
from xiaozhi.tools.reminders import ReminderService, add_reminder, cancel_reminder, list_reminders


@pytest.fixture
def conn(tmp_path):
    return db.connect(tmp_path / "r.db")


def test_add_reminder_in_minutes(conn):
    out = add_reminder({"text": "uống thuốc", "due_in_minutes": 10}, conn)
    assert "uống thuốc" in out and "#1" in out
    rows = db.list_reminders(conn)
    assert len(rows) == 1 and rows[0]["status"] == "pending"


def test_add_reminder_at_datetime(conn):
    out = add_reminder({"text": "họp", "due_at": "2026-12-20 09:30"}, conn)
    assert "09:30" in out
    rows = db.list_reminders(conn)
    assert rows[0]["due_at"].startswith("2026-12-20T09:30")


def test_add_reminder_bad_args(conn):
    with pytest.raises(ToolError):
        add_reminder({"text": ""}, conn)
    with pytest.raises(ToolError):
        add_reminder({"text": "x"}, conn)  # thiếu thời điểm
    with pytest.raises(ToolError):
        add_reminder({"text": "x", "due_at": "hôm qua"}, conn)
    with pytest.raises(ToolError):
        add_reminder({"text": "x", "due_in_minutes": "abc"}, conn)


def test_list_and_cancel(conn):
    rid = db.add_reminder(conn, "việc A", "2026-12-19T08:00:00+07:00")
    out = list_reminders({}, conn)
    assert "việc A" in out and f"#{rid}" in out
    assert "huỷ" in cancel_reminder({"id": rid}, conn)
    assert "không có" in list_reminders({}, conn).lower()
    assert "không tìm thấy" in cancel_reminder({"id": rid}, conn).lower()


def test_cancel_bad_id(conn):
    with pytest.raises(ToolError):
        cancel_reminder({"id": "abc"}, conn)


def test_service_check_once_notifies_due(conn):
    sent = []
    db.add_reminder(conn, "đã đến hạn", "2020-01-01T00:00:00+07:00")
    db.add_reminder(conn, "sắp tới", "2999-01-01T00:00:00+07:00")
    service = ReminderService(conn, notifier=lambda t, m: sent.append((t, m)))

    assert service.check_once() == 1
    assert sent == [("Nhắc việc", "đã đến hạn")]
    assert db.due_reminders(conn, "2026-12-18T00:00:00+07:00") == []  # đã done
    # không notify lần 2
    assert service.check_once() == 0


def test_service_start_stop(conn):
    service = ReminderService(conn, notifier=lambda t, m: None, interval_seconds=3600)
    service.start()
    assert service._scheduler is not None
    service.start()  # idempotent
    service.stop()
    assert service._scheduler is None


def test_service_survives_notifier_failure(conn):
    def boom(title, message):
        raise RuntimeError("toast hỏng")

    db.add_reminder(conn, "việc", "2020-01-01T00:00:00+07:00")
    service = ReminderService(conn, notifier=boom)
    assert service.check_once() == 1  # notifier lỗi không làm sập service
    assert db.due_reminders(conn, "2026-12-18T00:00:00+07:00") == []  # vẫn done


def test_notify_never_raises():
    assert notifier.notify("Tiêu đề", "Nội dung kiểm thử") in ("plyer", "log")


def test_registry_tools_for_reminders(conn):
    reg = build_default_registry(conn=conn)
    out = reg.execute("add_reminder", {"text": "test qua registry", "due_in_minutes": 1})
    assert "test qua registry" in out
    assert "test qua registry" in reg.execute("list_reminders", {})
    assert "Đã huỷ" in reg.execute("cancel_reminder", {"id": 1})
