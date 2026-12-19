"""Kiểu dữ liệu dùng chung cho mọi nhà cung cấp LLM."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

# role: "system" | "user" | "assistant" | "tool"
Message = dict[str, Any]


# -- Lỗi ------------------------------------------------------------------
class LLMError(Exception):
    """Lỗi tổng quát của nhà cung cấp LLM."""


class LLMNetworkError(LLMError):
    """Không có mạng, hết kết nối, timeout, lỗi 5xx — nên thử provider khác."""


class LLMRateLimitError(LLMError):
    """HTTP 429 — hết hạn mức, nên thử provider khác."""


class LLMAuthError(LLMError):
    """HTTP 401/403 — key sai hoặc hết quyền."""


# -- Dữ liệu ---------------------------------------------------------------
@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema

    def to_openai(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    # Dữ liệu provider gửi thêm cần giữ nguyên khi gửi lại (Gemini: thought_signature
    # trong extra_content.google — thiếu là API 400 ở vòng tool kế tiếp)
    extra_content: dict[str, Any] | None = None


@dataclass
class ChatReply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    extra_content: dict[str, Any] | None = None  # extra_content cấp message (Gemini)


# -- Interface ---------------------------------------------------------------
class BaseLLMClient(ABC):
    """Một nhà cung cấp LLM (Gemini, Groq, Ollama, mock...)."""

    name: str = "?"

    @abstractmethod
    def chat(self, messages: list[Message], tools: list[ToolSpec] | None = None) -> ChatReply:
        """Gọi chat completion. Ném LLMNetworkError/LLMRateLimitError/LLMAuthError."""

    @abstractmethod
    def ping(self) -> tuple[bool, str]:
        """Kiểm tra kết nối/key. Trả (True, 'OK') hoặc (False, lý do)."""

    def __repr__(self) -> str:  # pragma: no cover - chỉ cho log
        return f"<{type(self).__name__} name={self.name!r}>"
