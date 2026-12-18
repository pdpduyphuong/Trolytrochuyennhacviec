"""Công cụ nhắc việc + dịch vụ chạy nền kiểm tra việc đến hạn.

Lưu SQLite (bảng reminders) + APScheduler quét định kỳ; khi đến hạn thì
thông báo (adapters.notifier) và đánh dấu 'done'.
Giới hạn: trên Android, nhắc chỉ chạy khi app còn hoạt động (xem PLAN.md).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from xiaozhi.storage import db
from xiaozhi.tools.registry import ToolError, ToolRegistry, schema_object

log = logging.getLogger(__name__)


def _parse_due(args: dict[str, Any]) -> datetime:
    now = datetime.now().astimezone()

    if args.get("due_in_minutes") not in (None, ""):
        try:
            minutes = float(args["due_in_minutes"])
        except (TypeError, ValueError) as exc:
            raise ToolError("due_in_minutes phải là số") from exc
        if minutes < 0:
            raise ToolError("due_in_minutes không được âm")
        return now + timedelta(minutes=minutes)

    raw = args.get("due_at")
    if raw:
        text = str(raw).strip()
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M"):
            try:
                naive = datetime.strptime(text, fmt)
                return naive.astimezone()
            except ValueError:
                continue
        try:
            parsed = datetime.fromisoformat(text)
            return parsed if parsed.tzinfo else parsed.astimezone()
        except ValueError as exc:
            raise ToolError(
                f"Không hiểu thời gian '{text}'. Dùng 'YYYY-MM-DD HH:MM' hoặc số phút."
            ) from exc

    raise ToolError("Cần 'due_in_minutes' (số phút) hoặc 'due_at' (YYYY-MM-DD HH:MM)")


def add_reminder(args: dict[str, Any], conn) -> str:
    text = str(args.get("text", "")).strip()
    if not text:
        raise ToolError("Nội dung nhắc việc rỗng")
    due = _parse_due(args)
    rid = db.add_reminder(conn, text, due.isoformat(timespec="seconds"))
    when = due.strftime("%H:%M ngày %d/%m/%Y")
    return f"Đã đặt nhắc việc #{rid}: '{text}' lúc {when}"


def list_reminders(args: dict[str, Any], conn) -> str:
    rows = db.list_reminders(conn, status="pending")
    if not rows:
        return "Hiện không có nhắc việc nào đang chờ."
    lines = [
        f"#{r['id']} [{r['due_at'][:16].replace('T', ' ')}] {r['text']}" for r in rows
    ]
    return "Các nhắc việc đang chờ:\n" + "\n".join(lines)


def cancel_reminder(args: dict[str, Any], conn) -> str:
    try:
        rid = int(args.get("id"))
    except (TypeError, ValueError) as exc:
        raise ToolError("id phải là số (xem danh sách bằng list_reminders)") from exc
    if db.cancel_reminder(conn, rid):
        return f"Đã huỷ nhắc việc #{rid}"
    return f"Không tìm thấy nhắc việc #{rid} đang chờ"


class ReminderService:
    """Quét nhắc việc đến hạn theo định kỳ (APScheduler)."""

    def __init__(self, conn, notifier=None, interval_seconds: int = 30):
        self.conn = conn
        self.notifier = notifier or _default_notifier
        self.interval = interval_seconds
        self._scheduler = None

    def check_once(self) -> int:
        """Quét một lần. Trả về số thông báo đã gửi (dùng cho test)."""
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        due = db.due_reminders(self.conn, now)
        for row in due:
            try:
                self.notifier("Nhắc việc", row["text"])
            except Exception as exc:
                log.warning("Notifier lỗi (%s) — vẫn đánh dấu done '%s'", exc, row["text"])
            finally:
                db.mark_reminder_done(self.conn, row["id"])
        return len(due)

    def start(self) -> None:
        if self._scheduler is not None:
            return
        from apscheduler.schedulers.background import BackgroundScheduler

        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(self.check_once, "interval", seconds=self.interval)
        scheduler.start()
        self._scheduler = scheduler
        log.info("ReminderService chạy (quét mỗi %ss)", self.interval)

    def stop(self) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None


def _default_notifier(title: str, message: str) -> None:
    from xiaozhi.adapters.notifier import notify

    notify(title, message)


def register(registry: ToolRegistry, conn) -> None:
    registry.register(
        name="add_reminder",
        description=(
            "Đặt nhắc việc. Truyền 'due_in_minutes' (số phút nữa) hoặc "
            "'due_at' (định dạng YYYY-MM-DD HH:MM)"
        ),
        parameters=schema_object(
            {
                "text": {"type": "string", "description": "Nội dung cần nhắc"},
                "due_in_minutes": {"type": "number", "description": "Số phút từ bây giờ"},
                "due_at": {"type": "string", "description": "Thời điểm YYYY-MM-DD HH:MM"},
            },
            required=["text"],
        ),
        handler=lambda args: add_reminder(args, conn),
        required=("text",),
    )
    registry.register(
        name="list_reminders",
        description="Liệt kê các nhắc việc đang chờ",
        parameters=schema_object({}, required=[]),
        handler=lambda args: list_reminders(args, conn),
        required=(),
    )
    registry.register(
        name="cancel_reminder",
        description="Huỷ một nhắc việc theo id",
        parameters=schema_object({"id": {"type": "integer", "description": "Mã nhắc việc"}}),
        handler=lambda args: cancel_reminder(args, conn),
    )
