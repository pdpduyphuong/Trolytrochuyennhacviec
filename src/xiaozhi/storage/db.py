"""SQLite: lịch sử hội thoại + bảng nhắc việc (dùng chung cho GĐ 1–2)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    meta TEXT
);
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
"""


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


# -- Lịch sử hội thoại -------------------------------------------------------
def save_message(conn: sqlite3.Connection, role: str, content: str, meta: str | None = None) -> int:
    cur = conn.execute(
        "INSERT INTO messages (created_at, role, content, meta) VALUES (?, ?, ?, ?)",
        (utcnow_iso(), role, content, meta),
    )
    conn.commit()
    return int(cur.lastrowid)


def load_history(conn: sqlite3.Connection, limit: int = 40) -> list[dict]:
    rows = conn.execute(
        "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def clear_history(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM messages")
    conn.commit()


# -- Nhắc việc ---------------------------------------------------------------
def add_reminder(conn: sqlite3.Connection, text: str, due_at: str) -> int:
    cur = conn.execute(
        "INSERT INTO reminders (created_at, due_at, text, status) VALUES (?, ?, ?, 'pending')",
        (utcnow_iso(), due_at, text),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_reminders(conn: sqlite3.Connection, status: str | None = "pending") -> list[dict]:
    if status is None:
        rows = conn.execute("SELECT * FROM reminders ORDER BY due_at").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE status = ? ORDER BY due_at", (status,)
        ).fetchall()
    return [dict(r) for r in rows]


def cancel_reminder(conn: sqlite3.Connection, reminder_id: int) -> bool:
    cur = conn.execute(
        "UPDATE reminders SET status = 'cancelled' WHERE id = ? AND status = 'pending'",
        (reminder_id,),
    )
    conn.commit()
    return cur.rowcount > 0


def mark_reminder_done(conn: sqlite3.Connection, reminder_id: int) -> bool:
    cur = conn.execute(
        "UPDATE reminders SET status = 'done' WHERE id = ? AND status = 'pending'",
        (reminder_id,),
    )
    conn.commit()
    return cur.rowcount > 0


def due_reminders(conn: sqlite3.Connection, now_iso: str) -> list[dict]:
    """Các nhắc việc còn pending mà thời điểm đã đến (so sánh chuỗi ISO)."""
    rows = conn.execute(
        "SELECT * FROM reminders WHERE status = 'pending' AND due_at <= ? ORDER BY due_at",
        (now_iso,),
    ).fetchall()
    return [dict(r) for r in rows]
