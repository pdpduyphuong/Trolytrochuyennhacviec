"""Danh sách công cụ mặc định của trợ lý."""

from __future__ import annotations

import sqlite3

from xiaozhi.tools.apps import register as register_apps
from xiaozhi.tools.registry import ToolRegistry
from xiaozhi.tools.reminders import register as register_reminders
from xiaozhi.tools.system import register as register_system
from xiaozhi.tools.web import register as register_web

__all__ = ["ToolRegistry", "build_default_registry"]


def build_default_registry(
    config=None,
    conn: sqlite3.Connection | None = None,
    dry_run: bool = False,
) -> ToolRegistry:
    """Tạo registry với đủ công cụ: mở web, mở app, giờ/ngày, nhắc việc.

    - `conn=None` -> dùng db trong thư mục dữ liệu (hoặc XIAOZHI_DATA_DIR).
    - `dry_run=True` -> open_url/open_app chỉ báo kế hoạch, không chạy thật
      (dùng cho test). Nhắc việc vẫn ghi db như bình thường.
    """
    from xiaozhi.storage import db

    if conn is None:
        if config is None:
            from xiaozhi.config import AppConfig

            config = AppConfig.load()
        conn = db.connect(config.path.parent / "history.db")

    registry = ToolRegistry()
    register_web(registry, dry_run=dry_run)
    register_apps(registry, dry_run=dry_run)
    register_system(registry)
    register_reminders(registry, conn)
    return registry
