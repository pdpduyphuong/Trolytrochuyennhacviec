"""Công cụ mở ứng dụng (giao tiếp với app_launcher theo nền tảng)."""

from __future__ import annotations

import logging
from typing import Any

from xiaozhi.adapters import app_launcher
from xiaozhi.tools.registry import ToolError, ToolRegistry, schema_object

log = logging.getLogger(__name__)


def open_app(args: dict[str, Any], dry_run: bool = False) -> str:
    name = str(args.get("name", "")).strip()
    if not name:
        raise ToolError("Thiếu tên ứng dụng")
    try:
        return app_launcher.launch(name, dry_run=dry_run)
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as exc:
        raise ToolError(str(exc)) from exc


def register(registry: ToolRegistry, dry_run: bool = False) -> None:
    registry.register(
        name="open_app",
        description=(
            "Khởi chạy một ứng dụng trên máy. Tên có thể là alias "
            "(notepad, chrome, word, calc, youtube, settings...) hoặc tên file .exe"
        ),
        parameters=schema_object(
            {"name": {"type": "string", "description": "Tên ứng dụng, vd: notepad"}}
        ),
        handler=lambda args: open_app(args, dry_run=dry_run),
        required=("name",),
    )
