"""Công cụ hệ thống: giờ, ngày."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from xiaozhi.tools.registry import ToolRegistry, schema_object

_WD = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]


def get_time(args: dict[str, Any] | None = None) -> str:
    now = datetime.now()
    return f"Bây giờ là {now.strftime('%H:%M')} giờ, ngày {now.strftime('%d/%m/%Y')}"


def get_date(args: dict[str, Any] | None = None) -> str:
    now = datetime.now()
    return f"Hôm nay là {_WD[now.weekday()]}, ngày {now.strftime('%d/%m/%Y')}"


def register(registry: ToolRegistry) -> None:
    registry.register(
        name="get_time",
        description="Xem giờ hiện tại",
        parameters=schema_object({}, required=[]),
        handler=get_time,
        required=(),
    )
    registry.register(
        name="get_date",
        description="Xem ngày hôm nay",
        parameters=schema_object({}, required=[]),
        handler=get_date,
        required=(),
    )
