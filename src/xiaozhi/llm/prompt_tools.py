"""Tool calling bằng prompt JSON — fallback cho model không hỗ trợ function calling.

Cách hoạt động: nhúng danh sách công cụ vào system prompt, yêu cầu model
trả về CHỈ một JSON dạng {"tool": "<tên>", "args": {...}} khi muốn gọi công cụ.
"""

from __future__ import annotations

import json
import re
from typing import Any

from xiaozhi.llm.base import (
    BaseLLMClient,
    ChatReply,
    Message,
    ToolCall,
    ToolSpec,
)

_INSTRUCTION = (
    "\n\nBạn CÓ THỂ dùng các công cụ sau. Nếu cần dùng, hãy trả lời bằng đúng "
    'một đối tượng JSON (không giải thích, không bao ngoài code fence): '
    '{"tool": "<tên công cụ>", "args": {...}}. Nếu không cần công cụ, trả lời bình thường.\n'
    "Danh sách công cụ:\n{tools}"
)


def build_system_prompt(base_prompt: str, tools: list[ToolSpec]) -> str:
    specs = [
        {"name": t.name, "description": t.description, "parameters": t.parameters}
        for t in tools
    ]
    # dùng replace (không dùng format) vì template có sẵn ví dụ JSON {…}
    instruction = _INSTRUCTION.replace(
        "{tools}", json.dumps(specs, ensure_ascii=False, indent=2)
    )
    return base_prompt + instruction


def _extract_json_object(text: str) -> dict[str, Any] | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
    # tìm object JSON cân bằng đầu tiên
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    chunk = text[start : i + 1]
                    try:
                        obj = json.loads(chunk)
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


def parse_tool_call(text: str) -> ToolCall | None:
    """Trả về ToolCall nếu nội dung là JSON gọi công cụ, ngược lại None."""
    obj = _extract_json_object(text)
    if not obj:
        return None
    name = obj.get("tool") or obj.get("name")
    if not isinstance(name, str) or not name:
        return None
    args = obj.get("args") or obj.get("arguments") or {}
    if not isinstance(args, dict):
        args = {}
    return ToolCall(id="prompt_1", name=name, arguments=args)


class PromptToolsClient(BaseLLMClient):
    """Bọc một client thường để giả lập function calling bằng prompt."""

    def __init__(self, inner: BaseLLMClient, base_prompt: str = "Bạn là trợ lý tiếng Việt."):
        self.inner = inner
        self.name = f"{inner.name}+prompt"
        self.base_prompt = base_prompt

    def chat(self, messages: list[Message], tools: list[ToolSpec] | None = None) -> ChatReply:
        msgs = [dict(m) for m in messages]
        if tools:
            # nhúng hướng dẫn vào system prompt (tạo bản sao, không đổi gốc)
            system = next((m for m in msgs if m.get("role") == "system"), None)
            if system is None:
                system = {"role": "system", "content": self.base_prompt}
                msgs.insert(0, system)
            system["content"] = build_system_prompt(str(system.get("content", "")), tools)

        reply = self.inner.chat(msgs, tools=None)  # không gửi tools thật
        if reply.tool_calls:
            return reply
        call = parse_tool_call(reply.text)
        if call is not None:
            return ChatReply(text="", tool_calls=[call])
        return reply

    def ping(self) -> tuple[bool, str]:
        return self.inner.ping()
