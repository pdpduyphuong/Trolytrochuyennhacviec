"""Bộ điều phối trợ lý: tin nhắn người dùng -> LLM -> (công cụ) -> trả lời."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from xiaozhi.config import AppConfig
from xiaozhi.llm.base import LLMError, Message, ToolCall
from xiaozhi.llm.router import LLMRouter
from xiaozhi.storage import db

log = logging.getLogger(__name__)


@dataclass
class ToolEvent:
    name: str
    arguments: dict[str, Any]
    result: str
    ok: bool


@dataclass
class AssistantResult:
    text: str
    provider: str = ""
    tool_events: list[ToolEvent] = field(default_factory=list)
    error: str = ""


class _DuckRegistry:
    """Chỉ để type-hint: registry cần specs() và execute()."""

    def specs(self):  # pragma: no cover - abstract
        raise NotImplementedError

    def execute(self, name: str, args: dict):  # pragma: no cover - abstract
        raise NotImplementedError


class Assistant:
    """Một phiên hội thoại. An toàn đa luồng nhờ check_same_thread=False ở db."""

    def __init__(
        self,
        config: AppConfig,
        router: LLMRouter,
        registry: _DuckRegistry | None = None,
        conn: sqlite3.Connection | None = None,
    ):
        self.config = config
        self.router = router
        self.registry = registry
        self.conn = conn
        self.messages: list[Message] = []
        if conn is not None:
            self.messages = [
                dict(m) for m in db.load_history(conn) if m["role"] in ("system", "user", "assistant")
            ]
        self._ensure_system()

    def _ensure_system(self) -> None:
        prompt = str(self.config.assistant.get("system_prompt", ""))
        if not self.messages or self.messages[0].get("role") != "system":
            self.messages.insert(0, {"role": "system", "content": prompt})

    def reset(self) -> None:
        """Xóa ngữ cảnh phiên (giữ nguyên lịch sử trong db)."""
        self.messages = []
        self._ensure_system()

    # -- Vòng lặp công cụ ---------------------------------------------------
    def ask(self, user_text: str) -> AssistantResult:
        tools = self.registry.specs() if self.registry else None
        self.messages.append({"role": "user", "content": user_text})
        if self.conn is not None:
            db.save_message(self.conn, "user", user_text)

        max_rounds = int(self.config.assistant.get("max_tool_rounds", 5))
        events: list[ToolEvent] = []

        for _ in range(max(1, max_rounds)):
            try:
                reply = self.router.chat(self.messages, tools)
            except LLMError as exc:
                log.error("LLM lỗi: %s", exc)
                if self.conn is not None:
                    db.save_message(self.conn, "assistant", f"[lỗi] {exc}")
                return AssistantResult(text="", provider=self.router.active_name,
                                       tool_events=events, error=str(exc))

            if not reply.tool_calls:
                msg: Message = {"role": "assistant", "content": reply.text}
                if reply.extra_content:  # Gemini thought_signature — giữ khi gửi lại
                    msg["extra_content"] = reply.extra_content
                self.messages.append(msg)
                if self.conn is not None:
                    db.save_message(self.conn, "assistant", reply.text)
                return AssistantResult(text=reply.text,
                                       provider=self.router.active_name, tool_events=events)

            # Ghi lại tin nhắn assistant kèm tool_calls theo định dạng OpenAI
            # (kèm extra_content/thought_signature nếu provider gửi — Gemini 400 nếu thiếu)
            tool_calls_out: list[Message] = []
            for i, c in enumerate(reply.tool_calls):
                entry: Message = {
                    "id": c.id or f"call_{i}",
                    "type": "function",
                    "function": {
                        "name": c.name,
                        "arguments": _dumps(c.arguments),
                    },
                }
                if c.extra_content:
                    entry["extra_content"] = c.extra_content
                tool_calls_out.append(entry)
            assistant_msg: Message = {
                "role": "assistant",
                "content": reply.text or "",
                "tool_calls": tool_calls_out,
            }
            if reply.extra_content:
                assistant_msg["extra_content"] = reply.extra_content
            self.messages.append(assistant_msg)
            for i, call in enumerate(reply.tool_calls):
                event = self._run_tool(call)
                events.append(event)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id or f"call_{i}",
                        "content": event.result,
                    }
                )

        # Hết vòng mà chưa có câu trả lời cuối
        text = "Xin lỗi, mình đã thử gọi công cụ quá nhiều lần mà chưa xong."
        self.messages.append({"role": "assistant", "content": text})
        if self.conn is not None:
            db.save_message(self.conn, "assistant", text)
        return AssistantResult(text=text, provider=self.router.active_name, tool_events=events)

    def ask_from_audio(self, wav_path, stt_fn=None, stt_config: dict | None = None) -> AssistantResult:
        """Push-to-talk: file âm thanh -> STT -> chat.

        `stt_fn(path) -> str` cho phép test/đổi nền tảng STT; mặc định dùng
        endpoint OpenAI-compatible trong config["stt"].
        """
        from pathlib import Path

        if stt_fn is None:
            from xiaozhi.voice.stt import transcribe

            cfg = stt_config or self.config.effective_stt()
            stt_fn = lambda p: transcribe(Path(p), cfg)  # noqa: E731
        try:
            text = stt_fn(wav_path)
        except LLMError as exc:
            return AssistantResult(text="", provider=self.router.active_name,
                                   error=f"Không nghe được: {exc}")
        text = (text or "").strip()
        if not text:
            return AssistantResult(text="", provider=self.router.active_name,
                                   error="Không nghe rõ bạn nói gì")
        return self.ask(text)

    def _run_tool(self, call: ToolCall) -> ToolEvent:
        if self.registry is None:
            return ToolEvent(call.name, call.arguments, "Công cụ không khả dụng", False)
        try:
            result = self.registry.execute(call.name, call.arguments)
            ok = True
        except Exception as exc:  # tool lỗi không được làm sập cả phiên
            log.warning("Tool %s lỗi: %s", call.name, exc)
            result, ok = f"Lỗi khi chạy {call.name}: {exc}", False
        log.info("Tool %s(%s) -> %s", call.name, call.arguments, result[:120])
        return ToolEvent(call.name, call.arguments, str(result), ok)


def _dumps(obj: Any) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False)
