"""Quản lý công cụ: đăng ký, JSON schema, kiểm tra tham số, dispatch an toàn."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable

from xiaozhi.llm.base import ToolSpec

log = logging.getLogger(__name__)


class ToolError(Exception):
    """Tham số sai hoặc công cụ không chạy được (trả về cho LLM, không sập app)."""


@dataclass
class Tool:
    spec: ToolSpec
    handler: Callable[[dict[str, Any]], Any]
    required: tuple[str, ...] = ()


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: Callable[[dict[str, Any]], Any],
        required: tuple[str, ...] = (),
    ) -> None:
        if name in self._tools:
            raise ValueError(f"Tool trùng tên: {name}")
        if not required:
            required = tuple((parameters.get("properties") or {}).keys())
        self._tools[name] = Tool(ToolSpec(name, description, parameters), handler, required)

    def specs(self) -> list[ToolSpec]:
        return [t.spec for t in self._tools.values()]

    def names(self) -> list[str]:
        return list(self._tools)

    def execute(self, name: str, args: dict[str, Any]) -> str:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolError(f"Không có công cụ tên '{name}'. Có: {', '.join(self.names())}")
        if not isinstance(args, dict):
            raise ToolError(f"Tham số của '{name}' phải là object JSON")
        missing = [k for k in tool.required if not args.get(k) and args.get(k) != 0]
        if missing:
            raise ToolError(f"'{name}' thiếu tham số: {', '.join(missing)}")
        result = tool.handler(args)
        if isinstance(result, str):
            return result
        return json.dumps(result, ensure_ascii=False, default=str)


def schema_object(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    """Tiện ích tạo JSON Schema object."""
    out: dict[str, Any] = {"type": "object", "properties": properties}
    out["required"] = required or list(properties)
    return out
