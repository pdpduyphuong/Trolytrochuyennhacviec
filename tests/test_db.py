"""Test SQLite: lịch sử hội thoại + nhắc việc."""

from __future__ import annotations

from xiaozhi.storage import db


def test_history_roundtrip(tmp_path):
    conn = db.connect(tmp_path / "h.db")
    db.save_message(conn, "user", "xin chào")
    db.save_message(conn, "assistant", "chào bạn")
    history = db.load_history(conn)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["content"] == "chào bạn"
    db.clear_history(conn)
    assert db.load_history(conn) == []


def test_reminder_add_list_cancel(tmp_path):
    conn = db.connect(tmp_path / "h.db")
    rid = db.add_reminder(conn, "họp nhóm", "2026-12-18T10:00:00+00:00")
    rows = db.list_reminders(conn)
    assert len(rows) == 1 and rows[0]["text"] == "họp nhóm"
    assert db.cancel_reminder(conn, rid) is True
    assert db.list_reminders(conn) == []  # đã huỷ không còn pending
    assert db.cancel_reminder(conn, rid) is False  # huỷ lần 2 không được


def test_due_reminders(tmp_path):
    conn = db.connect(tmp_path / "h.db")
    db.add_reminder(conn, "quá khứ", "2020-01-01T00:00:00+00:00")
    db.add_reminder(conn, "tương lai", "2999-01-01T00:00:00+00:00")
    due = db.due_reminders(conn, "2026-12-18T00:00:00+00:00")
    assert len(due) == 1 and due[0]["text"] == "quá khứ"
    db.mark_reminder_done(conn, due[0]["id"])
    assert db.due_reminders(conn, "2026-12-18T00:00:00+00:00") == []


def test_schema_created_twice_is_idempotent(tmp_path):
    path = tmp_path / "h.db"
    db.connect(path).close()
    conn = db.connect(path)  # không báo lỗi bảng đã tồn tại
    assert db.list_reminders(conn) == []
