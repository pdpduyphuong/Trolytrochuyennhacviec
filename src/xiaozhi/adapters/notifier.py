"""Thông báo hệ thống theo nền tảng (Windows: plyer/toast, Android: plyer, fallback: log)."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def notify(title: str, message: str) -> str:
    """Hiện thông báo. Trả về "plyer" nếu thấy thông báo, "log" nếu chỉ ghi log.

    Không ném lỗi: thông báo không được làm sập luồng nhắc việc.
    """
    try:
        from plyer import notification  # type: ignore[import-not-found]

        notification.notify(title=title, message=message, timeout=10)
        log.info("Thông báo: %s — %s", title, message)
        return "plyer"
    except Exception as exc:  # plyer thiếu/hết quyền/thiếu desktop
        log.info("Không hiện được toast (%s); ghi log: %s — %s", exc, title, message)
        print(f"[Nhắc việc] {title}: {message}")
        return "log"
